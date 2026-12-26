FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    GX_ANALYTICS_ENABLED=false

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY pyproject.toml README.md ./
COPY inventerreur ./inventerreur
RUN pip install --no-deps . && useradd --create-home qc && mkdir -p /app/donnees /app/rapports && chown -R qc /app
USER qc

ENTRYPOINT ["python", "-m", "inventerreur"]
CMD ["servir"]
