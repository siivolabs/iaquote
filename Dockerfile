FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    PORT=8094 DATABASE_PATH=/data/devisia.sqlite
WORKDIR /app
COPY pyproject.toml README.md /app/
COPY app /app/app
RUN pip install . \
    && mkdir -p /data \
    && chown -R 10001:0 /app /data \
    && chmod 0750 /data
# Identité historique d'IAQuote. Ne pas la modifier sans migration explicite du volume.
USER 10001:0
VOLUME ["/data"]
EXPOSE 8094
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8094/api/health', timeout=3)"
CMD ["gunicorn", "--bind", "0.0.0.0:8094", "--workers", "1", "--threads", "8", "--timeout", "240", "app:create_app()"]
