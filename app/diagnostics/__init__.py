"""Diagnostics embarqués et isolés d'IAQuote.

La suite est volontairement indépendante de Flask, SQLite et Ollama. L'interface
ne fait que déclencher des catégories prédéfinies dans un processus enfant.
"""

from .catalog import BASELINE_VERSION, CATEGORIES, KNOWN_DEFECTS
from .runner import run_diagnostics

__all__ = ["BASELINE_VERSION", "CATEGORIES", "KNOWN_DEFECTS", "run_diagnostics"]
