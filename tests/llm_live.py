"""Test réel des backends LLM (chemin A) : python tests/llm_live.py

Demande Ollama (qwen3.5:4b) et la CLI claude ; coûte environ 0,01 $. Pas dans le smoke test.
"""
import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

import llm  # noqa: E402
from core import events  # noqa: E402
from core.contracts import FINDINGS_SCHEMA, Ctx  # noqa: E402

assert llm.is_claude("sonnet") and llm.is_claude("claude-opus-5-5") and not llm.is_claude("qwen3.5:4b")

config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
ctx = Ctx(repo=ROOT / "tests" / "fixture", run_id=f"llm-live-{uuid.uuid4().hex[:4]}", mode="hybride",
          config=config, inventory={}, ask=llm.ask, emit=events.emit)
prompt = ("Fichier index.html (chaque ligne commence par son numéro) :\n"
          "4:   <img src=\"logo.png\">\n"
          "Une seule question : cette ligne contient-elle une image sans attribut alt ? "
          "Si oui, un constat avec line=4.")

for model in (config["models"]["local"], "haiku"):
    out = llm.ask(prompt, model=model, schema=FINDINGS_SCHEMA, files=["index.html"], ctx=ctx, task_id="live")
    assert isinstance(out.get("findings"), list), out
    print(f"{model} -> {out}")

evts = [json.loads(e) for e in (events.RUNS_DIR / ctx.run_id / "events.jsonl").read_text(encoding="utf-8").splitlines()]
assert [e["status"] for e in evts] == ["ok", "ok"], evts
assert all(e["tokens_in"] > 0 and e["ms"] > 0 for e in evts), evts
assert evts[1]["cost_usd"] > 0, evts[1]

try:
    llm.ask("x", model="modele-inexistant:1b", ctx=ctx)
    raise AssertionError("un modèle inexistant aurait dû lever LLMError")
except llm.LLMError as e:
    print(f"erreur attendue -> {e}")

print("llm live OK")
