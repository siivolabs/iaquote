from __future__ import annotations

import argparse
import importlib
import json
import time
import traceback
import unittest
from unittest.mock import patch

from .catalog import BASELINE_VERSION, CATEGORIES, KNOWN_DEFECTS


class DiagnosticResult(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.items: list[dict] = []
        self._started: dict[int, float] = {}

    @staticmethod
    def _metadata(test) -> dict:
        method = getattr(test, test._testMethodName)
        return dict(getattr(method, "diagnostic_meta", {
            "id": test.id(), "expected": "succès", "component": test.__class__.__module__,
        }))

    def startTest(self, test):
        super().startTest(test)
        self._started[id(test)] = time.perf_counter()

    def _record(self, test, status: str, detail: str = ""):
        meta = self._metadata(test)
        baseline = KNOWN_DEFECTS.get(meta["id"])
        if status == "passed" and baseline:
            status = "fixed"
        elif status == "failed" and baseline:
            status = "known_defect"
        elapsed = round((time.perf_counter() - self._started.pop(id(test), time.perf_counter())) * 1000, 2)
        self.items.append({
            **meta,
            "name": test._testMethodName,
            "status": status,
            "detail": detail[-4000:],
            "duration_ms": elapsed,
            "baseline": baseline,
        })

    def addSuccess(self, test):
        super().addSuccess(test)
        self._record(test, "passed")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._record(test, "failed", self._exc_info_to_string(err, test))

    def addError(self, test, err):
        super().addError(test, err)
        self._record(test, "error", self._exc_info_to_string(err, test))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._record(test, "skipped", reason)


def _forbidden(name: str):
    def blocked(*args, **kwargs):
        raise AssertionError(f"Accès interdit pendant les diagnostics isolés : {name}")
    return blocked


def execute(category: str) -> dict:
    if category not in CATEGORIES:
        raise ValueError(f"Catégorie inconnue : {category}")
    started = time.perf_counter()
    definition = CATEGORIES[category]
    module = importlib.import_module(definition["module"])
    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    result = DiagnosticResult()

    # Les gardes vivent uniquement dans ce processus enfant. Elles ne touchent
    # ni les requêtes de production, ni la connexion SQLite de l'application.
    with patch("sqlite3.connect", _forbidden("SQLite")), \
         patch("requests.sessions.Session.request", _forbidden("réseau/Ollama")), \
         patch("app.services.ollama.generate_json", _forbidden("génération IA")):
        suite.run(result)

    counts = {name: 0 for name in ("passed", "fixed", "known_defect", "failed", "error", "skipped")}
    for item in result.items:
        counts[item["status"]] += 1
    return {
        "category": category,
        "label": definition["label"],
        "description": definition["description"],
        "baseline_version": BASELINE_VERSION,
        "counts": counts,
        "total": len(result.items),
        "ok": counts["failed"] == 0 and counts["error"] == 0,
        "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        "tests": sorted(result.items, key=lambda item: item["id"]),
        "isolation": {"database_writes": False, "network_calls": False, "ai_calls": False},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--category", required=True, choices=list(CATEGORIES))
    args = parser.parse_args(argv)
    try:
        payload = execute(args.category)
    except Exception as exc:  # pragma: no cover - garde de protocole du processus enfant
        payload = {
            "category": args.category,
            "ok": False,
            "fatal": True,
            "error": str(exc),
            "traceback": traceback.format_exc()[-4000:],
        }
    print(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    return 0 if payload.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
