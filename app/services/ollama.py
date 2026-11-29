from __future__ import annotations

import json
import re
import time

import requests


class OllamaError(RuntimeError):
    def __init__(self, message: str, kind: str = "ollama_error", duration_ms: int | None = None):
        super().__init__(message)
        self.kind = kind
        self.duration_ms = duration_ms


def _extract_json(text: str) -> dict:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S | re.I).strip()
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except ValueError:
        pass
    decoder = json.JSONDecoder()
    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            data, _ = decoder.raw_decode(text[index:])
            if isinstance(data, dict):
                return data
        except ValueError:
            continue
    raise OllamaError("La réponse du modèle ne contient pas d'objet JSON exploitable.", "invalid_json")


def generate_json(config: dict, system: str, prompt: str) -> dict:
    started = time.monotonic()
    url = f"{config['OLLAMA_BASE_URL']}/api/chat"
    payload = {
        "model": config["OLLAMA_MODEL"], "stream": False, "format": "json",
        "options": {"temperature": 0.15, "num_ctx": 32768},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
    }
    try:
        response = requests.post(url, json=payload, timeout=float(config["OLLAMA_TIMEOUT_SECONDS"]))
        response.raise_for_status()
        body = response.json()
        data = _extract_json(((body.get("message") or {}).get("content") or body.get("response") or ""))
        # Keep the model answer backward compatible while exposing the native
        # Ollama counters to the proposal engine.  The reserved key is ignored
        # by output normalization and is never shown to the client.
        data["_ollama_meta"] = {
            "prompt_tokens": int(body.get("prompt_eval_count") or 0),
            "completion_tokens": int(body.get("eval_count") or 0),
            "duration_ms": int((time.monotonic() - started) * 1000),
            "done_reason": str(body.get("done_reason") or ""),
        }
        return data
    except requests.Timeout as exc:
        raise OllamaError("Ollama n'a pas répondu avant l'expiration du délai.", "timeout", int((time.monotonic()-started)*1000)) from exc
    except requests.ConnectionError as exc:
        raise OllamaError("Ollama est indisponible ou inaccessible.", "connection", int((time.monotonic()-started)*1000)) from exc
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else "?"
        raise OllamaError(f"Ollama a retourné une erreur HTTP {status}.", "http", int((time.monotonic()-started)*1000)) from exc
    except (requests.RequestException, ValueError, TypeError) as exc:
        raise OllamaError(str(exc), "protocol", int((time.monotonic()-started)*1000)) from exc


def classify_article(config: dict, designation: str, category: str, technical: dict) -> str:
    cfg = dict(config)
    cfg["OLLAMA_TIMEOUT_SECONDS"] = min(float(config.get("OLLAMA_TIMEOUT_SECONDS", 180)), 15.0)
    data = generate_json(cfg, "Classe un article de catalogue. Réponds uniquement en JSON.", json.dumps({
        "designation": designation, "categorie": category, "caracteristiques": technical,
        "types_autorises": ["hardware", "software", "service", "pack"],
        "format": {"article_type": "hardware|software|service|pack"},
    }, ensure_ascii=False))
    value = str(data.get("article_type") or "")
    if value not in {"hardware", "software", "service", "pack"}:
        raise OllamaError("Classification invalide.", "invalid_output")
    return value