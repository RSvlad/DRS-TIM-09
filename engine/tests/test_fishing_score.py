import pytest

from app import fishing_score
from app.fishing_score.algorithm import category, score_days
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

    def eval(self, script, numkeys, key, queue, job, ttl, job_id):
        assert numkeys == 2 and queue == fishing_score.QUEUE_KEY
        if key not in self.values:
            self.values[key] = job
            self.queue.append(job_id)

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
    ScoreWorker(client).process(client.queue.pop())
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
    ScoreWorker(client).process(job["id"])
    assert fishing_score.get_score_job(job["id"])["status"] == "failed"


def test_redis_greska_je_503(monkeypatch):
    monkeypatch.setattr(fishing_score, "get_redis", lambda: BrokenRedis())
    with pytest.raises(ApiError) as error:
        fishing_score.enqueue_scores({"daily": [day()]})
    assert error.value.status_code == 503


def test_komande_su_registrovane(app):
    runner = app.test_cli_runner()
    assert runner.invoke(args=["fishing-score", "--help"]).exit_code == 0
    assert runner.invoke(args=["fishing-score-worker", "--help"]).exit_code == 0
