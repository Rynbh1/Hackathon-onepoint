"""Découverte automatique des checks — FIGÉ.

Tout module checks/**/*.py (sauf ceux qui commencent par "_") qui expose CHECK ou CHECKS.
Personne n'édite de registre central : ajouter un fichier suffit.
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKS_DIR = ROOT / "checks"


def load_checks(config: dict, axes: list[str] | None = None) -> list:
    """Checks activés, surcharges de config.yaml appliquées (enabled, params, model)."""
    overrides = config.get("checks") or {}
    found = {}
    for py in sorted(CHECKS_DIR.rglob("*.py")):
        if py.name.startswith("_"):
            continue
        module = ".".join(py.relative_to(ROOT).with_suffix("").parts)
        try:
            mod = importlib.import_module(module)
            checks = getattr(mod, "CHECKS", None) or [mod.CHECK]
        except Exception as e:  # un check cassé ne doit pas casser main
            print(f"[!] {module} ignore : {e!r}", file=sys.stderr)
            continue
        for c in checks:
            if c.id in found:
                raise ValueError(f"id de check duplique : {c.id} ({module})")
            o = overrides.get(c.id) or {}
            # modifié sur place : CHECK.params dans run() voit donc les surcharges
            c.enabled = o.get("enabled", c.enabled)
            c.params = {**c.params, **(o.get("params") or {})}
            c.model = o.get("model", c.model)
            found[c.id] = c
    return [c for c in found.values() if c.enabled and (not axes or c.axis in axes)]
