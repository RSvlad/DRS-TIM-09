"""Gunicorn podesavanja za engine (Docker i deployment, npr. Render): `gunicorn --config gunicorn.conf.py wsgi:app`.

gevent worker je potreban za WebSocket (Flask-SocketIO, app/realtime.py). Samo jedan worker, jer su WebSocket sobe
u memoriji procesa (vidi ogranicenje u app/realtime.py); vise istovremenih zahteva obradjuju gevent greenlet-i.
"""
import os

# Flask-SocketIO u ovom procesu koristi gevent (bez ovoga `flask run` i radnici ostaju na "threading").
os.environ.setdefault("SOCKETIO_ASYNC_MODE", "gevent")

# Render i slicni servisi zadaju port preko PORT; inace ENGINE_HOST i ENGINE_PORT, kao i do sada.
bind = "{}:{}".format(
    os.environ.get("ENGINE_HOST") or "0.0.0.0",
    os.environ.get("PORT") or os.environ.get("ENGINE_PORT") or "5000",
)

worker_class = "gevent"
workers = 1
# Ne ukljucivati preload_app: gunicorn tada importuje aplikaciju pre nego sto gevent worker patch-uje standardnu
# biblioteku, pa threading.Lock i pozadinski zadatak u app/realtime.py prestaju da budu gevent-bezbedni, bez greske.

# Kod gevent worker-a timeout je samo provera da je worker ziv (heartbeat), ne ogranicava trajanje zahteva,
# pa se duga WebSocket veza ne prekida zbog njega.
timeout = 120
graceful_timeout = 20
accesslog = "-"
errorlog = "-"


def post_worker_init(worker):
    # psycopg2 je blokirajuci drajver; sa ovim upiti u bazu ne zaustavljaju ostale greenlet-e.
    from psycogreen.gevent import patch_psycopg

    patch_psycopg()
