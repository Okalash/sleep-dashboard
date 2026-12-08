FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SDASH_DATA=/data \
    SDASH_PORT=8787

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --system --uid 1001 --home /app sdash \
    && mkdir -p /data && chown sdash /data

COPY sleepdash ./sleepdash

USER sdash
EXPOSE 8787
VOLUME ["/data"]

HEALTHCHECK --interval=5m --timeout=5s --start-period=20s \
    CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:%s/healthz' % os.environ.get('SDASH_PORT','8787'),timeout=4)" || exit 1

CMD ["python", "-m", "sleepdash"]
