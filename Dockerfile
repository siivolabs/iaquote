FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY pyproject.toml MANIFEST.in README.md ./
COPY app ./app
RUN pip install . && mkdir -p /data && chown 10001:0 /data && chmod 0750 /data
# Identité historique des versions 0.3.x/0.4.1 : ne pas modifier.
USER 10001:0
EXPOSE 8094
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8094/api/health',timeout=3)"
CMD ["gunicorn","--bind","0.0.0.0:8094","--workers","1","--threads","8","--timeout","240","app:create_app()"]
