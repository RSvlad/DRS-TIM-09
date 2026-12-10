# Engine (Flask). Build kontekst je koren repozitorijuma (vidi docker-compose.yml).
FROM python:3.9-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Font sa nasim slovima za PDF izvestaj (app/reports/pdf.py).
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# Zavisnosti tacno po Pipfile.lock (--deploy prekida build ako lock nije u skladu sa Pipfile).
COPY engine/Pipfile engine/Pipfile.lock ./
RUN pip install pipenv \
    && pipenv install --deploy --system \
    && pip uninstall -y pipenv

COPY engine/ .

# Neprivilegovan korisnik.
RUN useradd --system --no-create-home engine
USER engine

EXPOSE 5000

# Migracije pri svakom startu, pa server. Host i port dolaze iz environment-a.
CMD ["sh", "-c", "flask --app wsgi db upgrade && exec flask --app wsgi run --host \"${ENGINE_HOST:-0.0.0.0}\" --port \"${ENGINE_PORT:-5000}\""]
