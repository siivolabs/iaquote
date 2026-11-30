from __future__ import annotations

import argparse
import json

from app.config import Config

from .catalog import CATEGORIES
from .runner import run_diagnostics


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exécute les diagnostics isolés IAQuote.")
    parser.add_argument("--category", choices=list(CATEGORIES))
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args(argv)
    result = run_diagnostics(args.category, version=Config.VERSION)
    print(json.dumps(result, ensure_ascii=False, indent=2 if args.pretty else None))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
