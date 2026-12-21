#!/bin/sh
# Pokretanje na Render-u (render.yaml). Besplatan plan nema background worker servise,
# pa worker-i rade kao zasebni procesi u istom kontejneru kao engine.
set -e

flask --app wsgi db upgrade

# Worker koji padne pokrece se ponovo posle 5 sekundi.
run_worker() {
    while true; do
        flask --app wsgi "$1" || echo "Worker $1 je pao, ponovno pokretanje za 5 s." >&2
        sleep 5
    done
}

run_worker mail-worker &
run_worker report-worker &
run_worker fishing-score-worker &

exec gunicorn --config gunicorn.conf.py wsgi:app
