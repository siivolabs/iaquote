from __future__ import annotations

import os


class Config:
    VERSION = "0.4.2"
    SECRET_KEY = os.getenv("SECRET_KEY", "iaquote-local-only")
    DATABASE_PATH = os.getenv("DATABASE_PATH", "/data/devisia.sqlite")
    OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434").rstrip("/")
    OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:32b")
    OLLAMA_TIMEOUT_SECONDS = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "180"))
    OLLAMA_CORRECTION_ATTEMPTS = max(0, int(os.getenv("OLLAMA_CORRECTION_ATTEMPTS", "2")))
    GENERATION_CANDIDATES_PER_ROLE = max(4, int(os.getenv("GENERATION_CANDIDATES_PER_ROLE", "18")))
    ENRICHMENT_DELAY_SECONDS = float(os.getenv("ENRICHMENT_DELAY_SECONDS", "30"))
    ENRICHMENT_BATCH_SIZE = int(os.getenv("ENRICHMENT_BATCH_SIZE", "0"))
    ENRICHMENT_URL_TEMPLATE = os.getenv("ENRICHMENT_URL_TEMPLATE", "")
    ENRICHMENT_ALLOWED_HOSTS = os.getenv("ENRICHMENT_ALLOWED_HOSTS", "")
