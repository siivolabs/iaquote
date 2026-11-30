from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from threading import Lock

from .catalog import BASELINE_VERSION, CATEGORIES, KNOWN_DEFECTS

_RUN_LOCK = Lock()


def category_cards() -> list[dict]:
    return [
        {"key": key, "label": value["label"], "description": value["description"]}
        for key, value in CATEGORIES.items()
    ]


def baseline_summary() -> dict:
    by_category = {key: 0 for key in CATEGORIES}
    for identifier in KNOWN_DEFECTS:
        prefix = identifier.split("-", 1)[0]
        category = {"CLS": "classification", "NORM": "normalization", "COMP": "compatibility"}.get(prefix)
        if category:
            by_category[category] += 1
    return {
        "version": BASELINE_VERSION,
        "known_defects": len(KNOWN_DEFECTS),
        "by_category": by_category,
        "items": [{"id": identifier, **value} for identifier, value in KNOWN_DEFECTS.items()],
    }


def _failed_category(category: str, message: str, duration_ms: float = 0.0) -> dict:
    definition = CATEGORIES[category]
    return {
        "category": category,
        "label": definition["label"],
        "description": definition["description"],
        "baseline_version": BASELINE_VERSION,
        "counts": {"passed": 0, "fixed": 0, "known_defect": 0, "failed": 0, "error": 1, "skipped": 0},
        "total": 1,
        "ok": False,
        "duration_ms": round(duration_ms, 2),
        "tests": [{
            "id": f"RUN-{category.upper()}", "name": "processus_isole", "status": "error",
            "expected": "exécution de la catégorie", "component": "app.diagnostics.runner", "detail": message,
            "duration_ms": round(duration_ms, 2), "baseline": None,
        }],
        "isolation": {"database_writes": False, "network_calls": False, "ai_calls": False},
    }


def _run_category(category: str, timeout: float) -> dict:
    started = time.perf_counter()
    env = os.environ.copy()
    env.update({
        "IAQUOTE_DIAGNOSTICS_CHILD": "1",
        "DATABASE_PATH": "/__iaquote_diagnostics__/forbidden.sqlite",
        "OLLAMA_BASE_URL": "http://127.0.0.1:1",
    })
    try:
        completed = subprocess.run(
            [sys.executable, "-m", "app.diagnostics.worker", "--category", category],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return _failed_category(category, f"Durée maximale de {timeout:g} s dépassée.", (time.perf_counter() - started) * 1000)
    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    if not lines:
        detail = completed.stderr.strip() or f"Le processus s'est terminé avec le code {completed.returncode}."
        return _failed_category(category, detail, (time.perf_counter() - started) * 1000)
    try:
        payload = json.loads(lines[-1])
    except json.JSONDecodeError:
        detail = "Sortie de diagnostic invalide.\n" + completed.stdout[-2000:] + "\n" + completed.stderr[-2000:]
        return _failed_category(category, detail, (time.perf_counter() - started) * 1000)
    if payload.get("fatal"):
        return _failed_category(category, payload.get("traceback") or payload.get("error") or "Erreur inconnue", (time.perf_counter() - started) * 1000)
    return payload


def run_diagnostics(category: str | None = None, *, version: str = "0.4.11.4", timeout: float = 15.0) -> dict:
    if category and category not in CATEGORIES:
        raise ValueError(f"Catégorie inconnue : {category}")
    selected = [category] if category else list(CATEGORIES)
    started = time.perf_counter()
    if not _RUN_LOCK.acquire(blocking=False):
        raise RuntimeError("Une exécution des diagnostics est déjà en cours.")
    try:
        groups = [_run_category(name, timeout) for name in selected]
    finally:
        _RUN_LOCK.release()

    counts = {name: 0 for name in ("passed", "fixed", "known_defect", "failed", "error", "skipped")}
    for group in groups:
        for name in counts:
            counts[name] += int(group.get("counts", {}).get(name, 0))
    return {
        "version": version,
        "baseline_version": BASELINE_VERSION,
        "scope": category or "all",
        "ok": counts["failed"] == 0 and counts["error"] == 0,
        "counts": counts,
        "total": sum(counts.values()),
        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        "categories": groups,
        "isolation": {"database_writes": False, "network_calls": False, "ai_calls": False},
    }
