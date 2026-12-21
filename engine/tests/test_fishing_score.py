import json

import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from app import fishing_score
from app.fishing_score.algorithm import category, score_days
from app.fishing_score import queue
from app.fishing_score.worker import ScoreWorker
from app.errors import ApiError
from fakes import BrokenRedis


def day(date="2026-06-01"):
    return dict(date=date, temperature_min=15, temperature_max=23, wind_speed_max=0, pressure=1018)


def changed_day(date="2026-06-01", **changes):
    result = day(date)
    result.update(changes)
    return result


def test_ocene_i_trend_pritiska():
    scores = score_days([
        day(), day("2026-06-02"), changed_day("2026-06-03", pressure=1028),
    ])
    assert scores[0]["score"] == 97  # prvi dan ima neutralan trend
    assert scores[1]["score"] == 100
    assert scores[2]["score"] < scores[1]["score"]
    assert all(item["recommendation"] for item in scores)
    assert scores[0]["category"] == "povoljni"


def test_granice_kategorija():
    assert [category(n) for n in (0, 39, 40, 69, 70, 100)] == [
        "nepovoljni", "nepovoljni", "umereni", "umereni", "povoljni", "povoljni",
    ]


def test_nepovoljni_i_nepotpuni_podaci():
    bad = changed_day(temperature_min=-10, temperature_max=0, wind_speed_max=50, pressure=970)
    assert score_days([bad])[0]["score"] == 4  # samo neutralan trend
    for field, value in [("temperature_min", None), ("wind_speed_max", None), ("pressure", float("nan")),
                         ("wind_speed_max", -1), ("temperature_min", 30)]:
        result = score_days([changed_day(**{field: value})])[0]
        assert result["score"] is None
        assert result["category"] is None
    # Ne koristi pritisak iz nekog ranijeg dana kad dan nedostaje.
    assert score_days([day(), day("2026-06-03")])[1]["score"] == 97


class ScoreRedis:
    def __init__(self):
        self.values = {}
        self.queue = []
        self.processing = {}
        self.now = 0

    def eval(self, script, numkeys, *args):
        assert numkeys == 2
        if script == fishing_score._ENQUEUE:
            key, queue_key, job, ttl, job_id = args
            assert queue_key == fishing_score.QUEUE_KEY
            if key not in self.values:
                self.values[key] = job
                self.queue.append(job_id)
            return 1
        if script == queue._CLAIM:
            _, _, prefix, lease, ttl, seconds = args
            if not self.queue:
                return None
            job_id = self.queue.pop(0)
            key = prefix + job_id
            job = json.loads(self.values[key])
            if job["status"] != "queued":
                return None
            job.update(status="running", lease=lease)
            self.values[key] = json.dumps(job)
            self.processing[job_id] = self.now + seconds
            return job_id
        if script == queue._RECOVER:
            _, _, prefix, ttl = args
            expired = [job_id for job_id, until in self.processing.items() if until <= self.now]
            for job_id in expired:
                key = prefix + job_id
                job = json.loads(self.values[key])
                if job["status"] == "running":
                    job["status"] = "queued"
                    job.pop("lease", None)
                    self.values[key] = json.dumps(job)
                    self.queue.append(job_id)
                del self.processing[job_id]
            return len(expired)
        if script == queue._COMPLETE:
            key, _, lease, result, ttl, job_id = args
            job = json.loads(self.values[key])
            if job["status"] != "running" or job.get("lease") != lease:
                return 0
            self.values[key] = result
            self.processing.pop(job_id, None)
            return 1
        raise AssertionError("Nepoznata Redis skripta")

    def get(self, key):
        return self.values.get(key)

    def set(self, key, value, ex):
        self.values[key] = value


def test_posao_se_racuna_u_workeru_i_ponovo_koristi(monkeypatch):
    client = ScoreRedis()
    monkeypatch.setattr(fishing_score, "get_redis", lambda: client)
    forecast = {"daily": [day(), day("2026-06-02")]}
    first = fishing_score.enqueue_scores(forecast)
    assert first["status"] == "queued" and first["scores"] is None
    assert fishing_score.enqueue_scores(forecast)["id"] == first["id"]
    assert client.queue == [first["id"]]
    assert ScoreWorker(client).run_once()
    result = fishing_score.get_score_job(first["id"])
    assert result["status"] == "done"
    assert [entry["score"] for entry in result["scores"]] == [97, 100]
    assert fishing_score.enqueue_scores(forecast) == result
    assert client.queue == []
    assert fishing_score.get_score_job("nepostojeci") is None


def test_neispravan_posao_je_failed(monkeypatch):
    client = ScoreRedis()
    monkeypatch.setattr(fishing_score, "get_redis", lambda: client)
    job = fishing_score.enqueue_scores({"daily": [day("neispravan-datum")]})
    assert ScoreWorker(client).run_once()
    assert fishing_score.get_score_job(job["id"])["status"] == "failed"


def test_prekinuti_posao_se_ponovo_obradjuje_i_stari_rezultat_se_odbacuje(monkeypatch):
    client = ScoreRedis()
    monkeypatch.setattr(fishing_score, "get_redis", lambda: client)
    job = fishing_score.enqueue_scores({"daily": [day()]})
    job_id, old_lease = queue.claim_job(client)
    assert job_id == job["id"]
    assert fishing_score.get_score_job(job_id)["status"] == "running"
    assert queue.recover_jobs(client) == 0

    # Worker je stao odmah posle preuzimanja.
    client.now += queue.LEASE_SECONDS
    assert queue.recover_jobs(client) == 1
    assert fishing_score.get_score_job(job_id)["status"] == "queued"
    new_id, new_lease = queue.claim_job(client)
    assert new_id == job_id and new_lease != old_lease
    assert not queue.complete_job(client, job_id, old_lease, {"status": "failed"})
    ScoreWorker(client).process(new_id, new_lease)
    assert fishing_score.get_score_job(job_id)["status"] == "done"
    assert not client.processing


def test_greska_veze_posle_preuzimanja_ne_gubi_posao(monkeypatch):
    client = ScoreRedis()
    monkeypatch.setattr(fishing_score, "get_redis", lambda: client)
    job = fishing_score.enqueue_scores({"daily": [day()]})
    worker = ScoreWorker(client)
    original_get = client.get

    def broken_get(key):
        raise RedisConnectionError("kratak prekid")

    monkeypatch.setattr(client, "get", broken_get)
    with pytest.raises(RedisConnectionError):
        worker.run_once()
    monkeypatch.setattr(client, "get", original_get)
    client.now += queue.LEASE_SECONDS
    assert worker.run_once()
    assert fishing_score.get_score_job(job["id"])["status"] == "done"


def test_redis_greska_je_503(monkeypatch):
    monkeypatch.setattr(fishing_score, "get_redis", lambda: BrokenRedis())
    with pytest.raises(ApiError) as error:
        fishing_score.enqueue_scores({"daily": [day()]})
    assert error.value.status_code == 503


def test_komande_su_registrovane(app):
    runner = app.test_cli_runner()
    assert runner.invoke(args=["fishing-score", "--help"]).exit_code == 0
    assert runner.invoke(args=["fishing-score-worker", "--help"]).exit_code == 0
