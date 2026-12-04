"""Planificateur et tâches à plusieurs fichiers (chemin A), sans LLM ni réseau : python tests/llm_planner.py"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import llm  # noqa: E402
from core.contracts import Check, Ctx, Finding, Task  # noqa: E402
from core.inventory import scan  # noqa: E402
from llm import planner  # noqa: E402

repo = Path(tempfile.mkdtemp())
for rel, text in {"index.html": "<img src=a.png>", "about.html": "<p>a</p>", "js/app.js": "eval(x)",
                  "js/jquery.min.js": "!function(){}", "routes/users.js": "app.get('/u/:id')",
                  "routes/admin.js": "app.get('/admin')"}.items():
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    (repo / rel).write_text(text + "\n", encoding="utf-8")
(repo / "logo.png").write_bytes(b"\x89PNG\x00\x00")
prompt = repo.parent / f"{repo.name}-p.md"
prompt.write_text("Tu es un auditeur. UNE seule tâche : trouver X.\n{file}\n{content}", encoding="utf-8")

CFG = {"models": {"local": "qwen3.5:4b", "cloud": "opus"}, "limits": {"local_max_lines": 400, "confidence_min": 0.7}}
LOCAL = Check(id="t.local", axis="a11y", kind="llm_local", applies_to=["*.html", "*.png"], prompt=str(prompt))
CLOUD = Check(id="t.cloud", axis="securite", kind="llm_cloud", applies_to=["*.js"], prompt=str(prompt))
HINTS = [Finding(axis="securite", check_id="secu.eval", severity="critique", file="js/app.js", line=1,
                 evidence="eval(x)", problem="p", fix="f")]


def ctx(mode, ask=None, planner_cfg="claude"):
    events = []
    c = Ctx(repo=repo, run_id="t", mode=mode, config={**CFG, "planner": planner_cfg}, inventory=scan(repo),
            ask=ask, emit=lambda run_id, stage, task_id="", status="ok", **kw: events.append((stage, status, kw)))
    return c, events


def files(tasks):
    return [t.files for t in tasks]


# --- plan simple : un fichier par tâche, inter-fichiers groupés, binaires jamais envoyés
c, ev = ctx("hybride", planner_cfg="simple")
p = planner.plan([LOCAL, CLOUD], HINTS, c)
assert files(p["t.local"]) == [["about.html"], ["index.html"]], p          # logo.png (binaire) exclu
assert files(p["t.cloud"]) == [["js/app.js", "js/jquery.min.js", "routes/admin.js", "routes/users.js"]], p
assert ev[-1][0] == "plan" and ev[-1][2]["source"] == "simple" and ev[-1][2]["n_files"] == 6, ev
c, _ = ctx("local")                                                           # local : pas de Claude, pas de groupe
assert files(planner.plan([CLOUD], HINTS, c)["t.cloud"]) == [["js/app.js"], ["js/jquery.min.js"], ["routes/admin.js"], ["routes/users.js"]]
assert planner._chunks([f"f{i}" for i in range(23)], {}) == [[f"f{i}" for i in range(k, min(k + 10, 23))] for k in (0, 10, 20)]
assert planner._chunks(["a", "b", "c"], {"a": 100_000, "b": 100_000, "c": 10}) == [["a"], ["b", "c"]]  # 150 Ko max


# --- plan de Claude : validé, check oublié repris en simple
def claude_ask(answer):
    seen = {}

    def ask(prompt, *, model, schema=None, files=None, ctx=None, task_id=""):
        seen.update(prompt=prompt, model=model, repo=ctx.repo, task_id=task_id)
        if isinstance(answer, Exception):
            raise answer
        return answer
    return ask, seen


ask, seen = claude_ask({"tasks": [
    {"check_id": "t.cloud", "files": ["routes/users.js", "routes/admin.js", "inventé.js", "routes/users.js"]},
    {"check_id": "inconnu", "files": ["index.html"]},
    {"check_id": "t.cloud", "files": ["js/app.js"]},                          # jquery.min.js écarté
]})
c, ev = ctx("hybride", ask)
p = planner.plan([LOCAL, CLOUD], HINTS, c)
assert files(p["t.cloud"]) == [["routes/users.js", "routes/admin.js"], ["js/app.js"]], p
assert [t.id for t in p["t.cloud"]] == ["t.cloud#0", "t.cloud#1"]
assert files(p["t.local"]) == [["about.html"], ["index.html"]], p            # oublié par Claude : plan simple
assert ev[-1][2]["source"] == "claude" and ev[-1][2]["dropped"] == 3, ev     # inventé + doublon + check inconnu
assert seen["repo"] is None and seen["task_id"] == "plan" and seen["model"] == "opus", seen  # aucun outil
assert "secu.eval×1" in seen["prompt"] and "trouver X" in seen["prompt"] and "logo.png" not in seen["prompt"]

ask, seen = claude_ask({"tasks": []})
planner.plan([CLOUD], HINTS, ctx("hybride", ask, planner_cfg="lecture")[0])
assert seen["repo"] == repo and str(repo) in seen["prompt"] and "Read, Grep, Glob" in seen["prompt"], seen  # lecture

for bad in (llm.LLMError("simulé"), {"tasks": [{"check_id": ["x"], "files": "a"}]}, {"tasks": "n'importe quoi"}):
    ask, _ = claude_ask(bad)
    c, ev = ctx("cloud", ask)
    p = planner.plan([LOCAL, CLOUD], HINTS, c)
    assert files(p["t.local"]) == [["about.html"], ["index.html"]] and len(p["t.cloud"]) == 1, (bad, p)
    assert ev[-1][2]["source"] == "simple" and "reason" in ev[-1][2], (bad, ev)
assert planner.plan([], [], ctx("hybride", claude_ask(AssertionError("ne doit pas être appelé"))[0])[0]) == {}


# --- exécution d'une tâche à plusieurs fichiers : un appel Claude, constats hors tâche jetés
GOOD = {"line": 1, "evidence": "app.get('/u/:id')", "problem": "p", "fix": "f", "severity": "critique", "confidence": 0.9}
calls = []


def group_ask(prompt, *, model, schema=None, files=None, task_id=""):
    calls.append((model, files, schema is llm.GROUP_SCHEMA, prompt))
    return {"findings": [{**GOOD, "file": "routes/users.js"}, {**GOOD, "file": "js/app.js"}, GOOD]}


c, ev = ctx("hybride", group_ask)
out = llm.run_tasks(CLOUD, [Task(id="g", check_id="t.cloud", files=["routes/users.js", "routes/admin.js"])], c)
assert [(f.file, f.source) for f in out] == [("routes/users.js", "claude")], out
assert len(calls) == 1 and calls[0][:3] == ("opus", ["routes/users.js", "routes/admin.js"], True)
assert "=== routes/admin.js ===\n1: app.get('/admin')" in calls[0][3] and "« === chemin === »" in calls[0][3]
assert [e[0] for e in ev] == ["llm_parse", "llm_parse"], ev                 # hors tâche + "file" manquant

calls.clear()
c, _ = ctx("local", lambda prompt, *, model, schema=None, files=None, task_id="": calls.append((model, files)) or {"findings": []})
llm.run_tasks(CLOUD, [Task(id="g", check_id="t.cloud", files=["routes/users.js", "routes/admin.js"])], c)
assert sorted(calls) == [("qwen3.5:4b", ["routes/admin.js"]), ("qwen3.5:4b", ["routes/users.js"])], calls  # local : un par un

print("llm planner OK")
