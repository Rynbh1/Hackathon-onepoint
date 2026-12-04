"""Routeur et cascade (chemin A), sans LLM ni réseau : python tests/llm_router.py"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import llm  # noqa: E402
from core.contracts import Check, Ctx  # noqa: E402

CFG = {"models": {"local": "qwen3.5:4b", "cloud": "opus"}, "limits": {"local_max_lines": 400, "confidence_min": 0.7}}
LOCAL, CLOUD, PINNED = (Check(id=f"t.{k}", axis="a11y", kind=kind, prompt="x.md", model=model)
                        for k, kind, model in (("l", "llm_local", None), ("c", "llm_cloud", None), ("p", "llm_local", "sonnet")))


def ctx(mode, ask=None, events=None):
    emit = (lambda run_id, stage, task_id="", status="ok", **kw: events.append((stage, status, kw))) if events is not None else None
    return Ctx(repo=ROOT / "tests" / "fixture", run_id="t", mode=mode, config=CFG, inventory={}, ask=ask, emit=emit)


# --- routeur
assert llm.route(LOCAL, 100, 3_000, ctx("hybride")) == "qwen3.5:4b"
assert llm.route(LOCAL, 401, 3_000, ctx("hybride")) == "opus"      # fichier long
assert llm.route(LOCAL, 1, 100_000, ctx("hybride")) == "opus"      # fichier minifié : 1 ligne énorme
assert llm.route(CLOUD, 10, 300, ctx("hybride")) == "opus"
assert llm.route(PINNED, 10, 300, ctx("hybride")) == "sonnet"
assert llm.route(CLOUD, 10, 300, ctx("local")) == "qwen3.5:4b"     # local : jamais de cloud
assert llm.route(PINNED, 10, 300, ctx("local")) == "qwen3.5:4b"
assert llm.route(LOCAL, 10, 300, ctx("cloud")) == "opus"
assert llm.route(PINNED, 10, 300, ctx("cloud")) == "sonnet"

# --- preuve et doute
lines = ["<html>", "<body>", "", '  <img src="logo.png">', "</body>"]
assert llm.evidence_at('4: <img src="logo.png">', 4, lines)        # numéro de ligne recopié
assert llm.evidence_at('<img  src="logo.png">', 2, lines)          # ± 3 lignes, espaces ignorés
assert not llm.evidence_at('<img src="autre.png">', 4, lines)
assert not llm.evidence_at("", 4, lines)
ok = {"line": 4, "evidence": '<img src="logo.png">', "confidence": 0.9}
assert llm.doubt([ok], lines, 0.7) == ""
assert llm.doubt([{**ok, "confidence": 0.5}], lines, 0.7).startswith("confiance")
assert llm.doubt([{**ok, "line": 40}], lines, 0.7).startswith("preuve")
assert llm.doubt([{"line": 4}], lines, 0.7) == "constat mal formé"

# --- cascade, avec un faux ask() : behaviour[modèle] = réponse, ou None pour un échec
prompt = Path(tempfile.mkdtemp()) / "p.md"
prompt.write_text("{file}\n{content}", encoding="utf-8")
CHECK = Check(id="t.img", axis="a11y", kind="llm_local", prompt=str(prompt))  # chemin absolu : PROMPTS_DIR ignoré
GOOD = {"line": 4, "evidence": '<img src="logo.png">', "problem": "p", "fix": "f", "severity": "majeure", "confidence": 0.9}
WRONG = {**GOOD, "evidence": "absent du fichier"}


def run(mode, behaviour):
    calls, events = [], []

    def ask(prompt, *, model, schema=None, files=None, task_id=""):
        calls.append(model)
        if behaviour[model] is None:
            raise llm.LLMError("simulé")
        return {"findings": behaviour[model]}

    out = llm.run_llm_check(CHECK, ["index.html"], ctx(mode, ask, events))
    return calls, [f.source for f in out], [e for e in events if e[0] == "cascade"]


assert run("hybride", {"qwen3.5:4b": [GOOD]})[:2] == (["qwen3.5:4b"], ["local"])                     # 4B crédible
calls, sources, cascade = run("hybride", {"qwen3.5:4b": [WRONG], "opus": [GOOD]})                      # preuve fausse
assert calls == ["qwen3.5:4b", "opus"] and sources == ["claude"] and "preuve" in cascade[0][2]["reason"], cascade
assert run("hybride", {"qwen3.5:4b": None, "opus": [GOOD]})[:2] == (["qwen3.5:4b", "opus"], ["claude"])  # 4B en échec
assert run("hybride", {"qwen3.5:4b": [WRONG], "opus": None})[:2] == (["qwen3.5:4b", "opus"], ["local"])  # Claude en échec
assert run("local", {"qwen3.5:4b": [WRONG]})[:2] == (["qwen3.5:4b"], ["local"])                        # local : pas de cascade
assert run("local", {"qwen3.5:4b": None})[:2] == (["qwen3.5:4b"], [])
assert run("cloud", {"opus": [GOOD]})[:2] == (["opus"], ["claude"])

print("llm router OK")
