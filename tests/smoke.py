"""Smoke test : python tests/smoke.py — doit afficher "smoke OK" avant chaque merge dans main.

Mode static : aucun vrai modèle appelé (ni Ollama ni Claude), donc rapide, gratuit et sans dépendance.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import audit  # noqa: E402
from core.contracts import Finding  # noqa: E402

run_dir = audit.main([str(ROOT / "tests" / "fixture"), "--mode", "static"])

found = json.loads((run_dir / "findings.json").read_text(encoding="utf-8"))
lines = sorted(f["line"] for f in found if f["check_id"] == "a11y.img_alt")
assert lines == [4, 6], f"a11y.img_alt attendu lignes [4, 6], obtenu {lines}"
assert "index.html:4" in (run_dir / "report.md").read_text(encoding="utf-8")

evts = [json.loads(e) for e in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]
errors = [e for e in evts if e["status"] == "error"]
assert not errors, f"checks en erreur : {errors}"
assert not [e for e in evts if e["stage"] == "llm"], "mode static : aucun appel LLM attendu"

try:
    Finding(axis="a11y", check_id="x", severity="grave", file="a", line=1, evidence="", problem="", fix="")
    raise AssertionError("severite invalide acceptee")
except ValueError:
    pass

print("smoke OK")
