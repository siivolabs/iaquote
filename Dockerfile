FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN addgroup --system iaquote && adduser --system --ingroup iaquote iaquote \
    && mkdir -p /data && chown -R iaquote:iaquote /data /app
COPY pyproject.toml README.md /app/
COPY app /app/app
RUN pip install .
USER iaquote
VOLUME ["/data"]
EXPOSE 8094
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8094/api/health', timeout=3)"
CMD ["gunicorn", "--bind", "0.0.0.0:8094", "--workers", "1", "--threads", "8", "--timeout", "240", "app:create_app()"]
