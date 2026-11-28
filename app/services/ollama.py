from __future__ import annotations

import json
import re
from typing import Any

import requests


class OllamaError(RuntimeError):
    pass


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
    raise OllamaError("La réponse du modèle ne contient pas d'objet JSON exploitable.")


def generate_json(config: dict, system: str, prompt: str) -> dict:
    url = f"{config['OLLAMA_BASE_URL']}/api/chat"
    payload = {
        "model": config["OLLAMA_MODEL"],
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.2, "num_ctx": 32768},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
    }
    try:
        response = requests.post(url, json=payload, timeout=float(config["OLLAMA_TIMEOUT_SECONDS"]))
        response.raise_for_status()
        body = response.json()
        return _extract_json(((body.get("message") or {}).get("content") or body.get("response") or ""))
    except (requests.RequestException, ValueError, TypeError) as exc:
        raise OllamaError(str(exc)) from exc


def classify_article(config: dict, designation: str, category: str, technical: dict) -> str:
    classification_config = dict(config)
    classification_config["OLLAMA_TIMEOUT_SECONDS"] = min(float(config.get("OLLAMA_TIMEOUT_SECONDS", 180)), 15.0)
    data = generate_json(
        classification_config,
        "Classe un article de catalogue. Réponds uniquement en JSON.",
        json.dumps({
            "designation": designation,
            "categorie": category,
            "caracteristiques": technical,
            "types_autorises": ["hardware", "software", "service", "pack"],
            "format": {"article_type": "hardware|software|service|pack"},
        }, ensure_ascii=False),
    )
    value = str(data.get("article_type") or "")
    if value not in {"hardware", "software", "service", "pack"}:
        raise OllamaError("Classification invalide.")
    return value
