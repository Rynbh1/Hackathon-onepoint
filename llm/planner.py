"""Planificateur — chemin A.

Avant les appels LLM, Claude lit les métadonnées du dépôt (chemins, tailles, constats statiques) et décide,
pour chaque check à prompt, quels fichiers valent un appel et lesquels se lisent ensemble. Il ne voit
aucun contenu de fichier. Sa sortie est validée ; au moindre problème, le plan simple prend le relais :
tous les fichiers candidats, un par tâche, checks inter-fichiers groupés par paquets.
"""
from __future__ import annotations

import dataclasses
from collections import Counter, defaultdict

import memory
from core.contracts import Task

from . import PROMPTS_DIR, LLMError

GROUP_MAX_FILES = 10
GROUP_MAX_KB = 150  # ≈ 50k tokens par appel Claude : au-delà, le groupe est coupé en deux
PLAN_SCHEMA = {
    "type": "object",
    "properties": {"tasks": {"type": "array", "items": {
        "type": "object",
        "properties": {"check_id": {"type": "string"}, "files": {"type": "array", "items": {"type": "string"}}},
        "required": ["check_id", "files"],
    }}},
    "required": ["tasks"],
}
PROMPT = """Tu planifies l'audit d'un dépôt de code. Tu ne vois que des métadonnées : chemins, tailles, constats des outils statiques.

Pour chaque check ci-dessous, choisis parmi ses candidats les fichiers qui méritent un appel LLM.
1. Écarte les bibliothèques tierces copiées dans le dépôt (jquery.min.js, bootstrap.css…), les fichiers minifiés ou générés, et ceux sans rapport avec la question du check. Dans le doute, garde le fichier.
2. Check llm_local : une tâche par fichier.
3. Check llm_cloud : regroupe dans une même tâche les fichiers à lire ensemble (route + middleware + modèle…), <MAX_FILES> fichiers au plus par tâche.
4. Recopie les chemins tels quels depuis les candidats ; n'en invente aucun.

## Checks
<CHECKS>

## Fichiers candidats (chemin | lignes | Ko | constats statiques | mémoire des audits précédents)
<FILES>

La colonne mémoire dit si le fichier a changé depuis le dernier audit et ce qui y avait été retenu.
Un fichier inchangé reste à auditer (sa réponse est déjà en mémoire, il ne coûte rien) ; elle sert à repérer
les zones à risque et les fichiers nouveaux ou modifiés.

Réponds avec le JSON demandé : {"tasks": [{"check_id": "...", "files": ["..."]}]}"""
READ_NOTE = ("\n\nTu peux ouvrir les fichiers (Read, Grep, Glob ; racine du dépôt : <ROOT>) quand les métadonnées "
             "ne suffisent pas pour décider. Lis seulement ce qui change ta décision : la vraie recherche de défauts "
             "se fait après toi.")


def plan(checks: list, hints: list, ctx) -> dict[str, list[Task]]:
    """Tâches de chaque check à prompt (clé : check.id). hints : constats statiques déjà trouvés."""
    sizes = {f["path"]: f["size"] for f in ctx.inventory["files"]}
    candidates = {c.id: [f["path"] for f in ctx.inventory["files"] if not f["binary"] and c.matches(f["path"])]
                  for c in checks}
    tasks = {c.id: _tasks(c, candidates[c.id], sizes, ctx) for c in checks}
    info = {"source": "simple"}
    if (any(candidates.values()) and ctx.mode in ("hybride", "cloud")
            and ctx.config.get("planner", "claude") in ("claude", "lecture")):
        try:
            planned, dropped = _claude_plan(checks, candidates, sizes, hints, ctx)
            for c in checks:  # check oublié par Claude : plan simple pour lui
                if candidates[c.id] and not planned[c.id]:
                    planned[c.id] = tasks[c.id]
            tasks, info = planned, {"source": "claude", "dropped": dropped}
        except LLMError as e:  # déjà tracé dans events.jsonl
            info["reason"] = f"Claude en échec : {e}"[:200]
        except Exception as e:  # réponse inattendue : le plan simple reste sûr
            info["reason"] = repr(e)[:200]
    ctx.emit(ctx.run_id, "plan", "", "ok", n_tasks=sum(map(len, tasks.values())),
             n_files=sum(len(t.files) for ts in tasks.values() for t in ts),
             n_candidates=sum(map(len, candidates.values())),
             tasks={cid: [t.files for t in ts] for cid, ts in tasks.items()}, **info)
    return tasks


def _tasks(check, files: list[str], sizes: dict, ctx) -> list[Task]:
    """Un fichier par tâche ; les checks llm_cloud (hors mode local) groupés par paquets."""
    grouped = check.kind == "llm_cloud" and ctx.mode != "local"
    groups = _chunks(files, sizes) if grouped else [[f] for f in files]
    executor = "claude" if grouped or ctx.mode == "cloud" else "local"
    return [Task(id=f"{check.id}#{i}", check_id=check.id, files=g, executor=executor) for i, g in enumerate(groups)]


def _chunks(files: list[str], sizes: dict) -> list[list[str]]:
    groups, kb = [[]], 0.0
    for f in files:
        k = sizes.get(f, 0) / 1024
        if groups[-1] and (len(groups[-1]) == GROUP_MAX_FILES or kb + k > GROUP_MAX_KB):
            groups.append([])
            kb = 0.0
        groups[-1].append(f)
        kb += k
    return [g for g in groups if g]


def _claude_plan(checks, candidates, sizes, hints, ctx) -> tuple[dict[str, list[Task]], int]:
    """Plan de Claude, validé : checks et chemins inconnus jetés, doublons retirés, groupes recoupés."""
    meta = {f["path"]: f for f in ctx.inventory["files"]}
    static = defaultdict(Counter)
    for h in hints:
        static[h.file][h.check_id] += 1
    mem = memory.get(ctx.run_id)
    rows = []
    for path in sorted({p for files in candidates.values() for p in files}):
        hint = ", ".join(f"{k}×{n}" for k, n in static[path].items()) or "-"
        note = mem.note(path) if mem else "-"
        rows.append(f"- {path} | {meta[path]['lines']} | {meta[path]['size'] // 1024} | {hint} | {note}")
    blocks = [f"### {c.id} ({c.kind})\nQuestion : {_question(c)}\nCandidats : {', '.join(candidates[c.id])}"
              for c in checks if candidates[c.id]]
    prompt = (PROMPT.replace("<MAX_FILES>", str(GROUP_MAX_FILES))
              .replace("<CHECKS>", "\n\n".join(blocks)).replace("<FILES>", "\n".join(rows)))
    reads = ctx.config.get("planner") == "lecture"
    if reads:
        prompt += READ_NOTE.replace("<ROOT>", str(ctx.repo))
    # repo=None : sans dépôt, claude -p n'a aucun outil, donc ne lit aucun fichier (métadonnées seules)
    answer = ctx.ask(prompt, model=ctx.config["models"]["cloud"], schema=PLAN_SCHEMA,
                     ctx=ctx if reads else dataclasses.replace(ctx, repo=None), task_id="plan")

    if not isinstance(answer.get("tasks"), list):
        raise ValueError(f"plan sans liste de tâches : {str(answer)[:100]}")
    by_id = {c.id: c for c in checks}
    tasks, seen, dropped = {c.id: [] for c in checks}, set(), 0
    for item in answer["tasks"]:
        check = by_id.get(item.get("check_id")) if isinstance(item, dict) else None
        files = item.get("files") if check else None
        if not isinstance(files, list):
            dropped += 1
            continue
        kept = []
        for f in files:
            if isinstance(f, str) and f in candidates[check.id] and (check.id, f) not in seen:
                seen.add((check.id, f))
                kept.append(f)
        dropped += len(files) - len(kept)
        for t in _tasks(check, kept, sizes, ctx):
            tasks[check.id].append(dataclasses.replace(t, id=f"{check.id}#{len(tasks[check.id])}"))
    return tasks, dropped


def _question(check) -> str:
    """Première ligne non vide du prompt du check : ce qu'il cherche."""
    text = (PROMPTS_DIR / check.prompt).read_text(encoding="utf-8")
    return next((line.strip() for line in text.splitlines() if line.strip()), "")[:300]
