"""Autocritique récursive — chemin A.

Après une réponse « constats » (FINDINGS_SCHEMA ou GROUP_SCHEMA), le même modèle relit sa propre
réponse face au code et rend une liste corrigée. Cette liste repart en critique, n fois au plus :

    refine(r, n) = r                                  si n == 0
                 = r                                  si critique(r) == r   (point fixe : il ne change plus d'avis)
                 = refine(critique(r), n - 1)         sinon

Garde-fous :
- une critique en échec (backend, JSON invalide) garde la réponse précédente ;
- un constat ajouté par la critique dont l'extrait n'est pas dans le code (ligne ± 3) est jeté :
  la critique peut retirer et corriger librement, mais pas halluciner ;
- seules les réponses à constats sont critiquées : ni le planificateur, ni la revue du vérificateur.

Critique : par défaut le modèle se relit lui-même (critic: same). Avec critic: cloud, les réponses du 4B
sont relues par Claude (models.cloud), qui peut aussi ouvrir les fichiers ; ignoré en mode local.

Réglage : config.yaml `self_critique: {rounds: n, critic: same|cloud|<modèle>, backends: [...]}`
ou `audit.py --critique n --critic cloud`.
Chaque tour est un appel llm.ask (journalisé, mis en mémoire) et un événement "critique" dans events.jsonl.
"""
from __future__ import annotations

import json
import re

PROMPT = """{task}

---
{header}
{previous}

Relis-la de façon critique, constat par constat, en regardant le code :
1. La ligne et l'extrait existent-ils exactement ? Sinon corrige-les, ou retire le constat.
2. Le défaut est-il réel et répond-il à la question posée ? Sinon retire le constat.
3. Sévérité et confiance sont-elles justes ? Corrige-les si besoin.
4. Ajoute un constat oublié seulement si tu en es certain.
Réponds avec la liste finale complète, au même format JSON : {{"findings": [...]}}. Liste vide si aucun constat ne tient."""

_WS = re.compile(r"\s+")
_NUM = re.compile(r"^\s*\d+:\s?")


def _norm(s: str) -> str:
    return _WS.sub(" ", _NUM.sub("", str(s))).strip()


def signature(items: list) -> frozenset:
    """Ce qui compte pour décider du point fixe : fichier, ligne, extrait, sévérité."""
    out = set()
    for it in items or []:
        if isinstance(it, dict):
            out.add((str(it.get("file", "")), it.get("line"), _norm(it.get("evidence", "")), it.get("severity")))
    return frozenset(out)


def _code_lines(ctx, files: list[str]) -> dict[str, list[str]]:
    lines = {}
    for f in files or []:
        try:
            lines[f] = ctx.read(f).split("\n")
        except OSError:
            pass
    return lines


def _grounded(item: dict, code: dict[str, list[str]], files: list[str], slack: int = 3) -> bool:
    """L'extrait du constat est-il dans le code, à sa ligne ± slack ?"""
    if not code:  # pas de fichier connu : rien à vérifier, on fait confiance
        return True
    rel = item.get("file") or (files[0] if len(files) == 1 else "")
    lines = code.get(rel)
    try:
        line = int(item["line"])
    except (KeyError, TypeError, ValueError):
        return False
    if lines is None:
        return False
    ev = _norm(item.get("evidence", "")).replace(" ", "")
    window = "".join(lines[max(line - 1 - slack, 0): line + slack]).replace(" ", "").replace("\t", "")
    return bool(ev) and ev in window


HEADER_SELF = "AUTOCRITIQUE (tour {round}/{rounds}). Voici ta réponse précédente à la tâche ci-dessus :"
HEADER_OTHER = ("RELECTURE (tour {round}/{rounds}). Un autre modèle, plus petit, a répondu à la tâche ci-dessus. "
                "Tu es son relecteur : ses erreurs typiques sont des faux positifs, des sévérités mal calibrées "
                "et des défauts manqués. Sa réponse :")


def refine(answer: dict, *, task: str, model: str, schema: dict, files: list[str] | None, ctx,
           task_id: str, ask, rounds: int, round_no: int = 1, critic: str | None = None) -> dict:
    """Critique récursive : rounds tours au plus, arrêt au point fixe.

    model : le modèle qui a produit la réponse ; critic : celui qui la relit (défaut : le même).
    Au tour 1 un critique externe relit l'autre modèle ; aux tours suivants il relit sa propre correction.
    """
    critic = critic or model
    if rounds - round_no < 0 or not isinstance(answer.get("findings"), list):
        return answer
    previous = answer["findings"]
    header = HEADER_OTHER if critic != model and round_no == 1 else HEADER_SELF
    prompt = PROMPT.format(task=task, header=header.format(round=round_no, rounds=rounds),
                           previous=json.dumps({"findings": previous}, ensure_ascii=False, indent=1))
    try:
        # critique=0 : un tour de critique n'est pas lui-même critiqué (la récursion est ici, pas dans ask)
        new = ask(prompt, model=critic, schema=schema, files=files, ctx=ctx,
                  task_id=f"{task_id}:critique{round_no}", critique=0)
    except Exception as e:  # LLMError ou autre : on garde la réponse précédente
        ctx.emit(ctx.run_id, "critique", task_id, "error", model=critic, round=round_no, error=repr(e)[:200])
        return answer
    items = new.get("findings") if isinstance(new, dict) else None
    if not isinstance(items, list):
        ctx.emit(ctx.run_id, "critique", task_id, "error", model=critic, round=round_no, error="pas de liste findings")
        return answer

    code = _code_lines(ctx, files)
    before = signature(previous)
    kept, dropped_new = [], 0
    for it in items:
        if not isinstance(it, dict):
            continue
        if signature([it]) <= before or _grounded(it, code, files or []):
            kept.append(it)
        else:
            dropped_new += 1  # ajout ou correction sans preuve dans le code : jeté
    after = signature(kept)
    fixed = after == before
    ctx.emit(ctx.run_id, "critique", task_id, "ok", model=critic, author=model, round=round_no,
             n_before=len(previous), n_after=len(kept), removed=len(before - after), added=len(after - before),
             ungrounded=dropped_new, fixed_point=fixed)
    # chaque constat porte le nom de son dernier relecteur : llm.doubt() n'escalade pas vers Claude
    # une réponse que Claude vient de relire (sinon la cascade referait tout et jetterait la critique)
    if fixed:
        return {**new, "findings": [{**it, "reviewed_by": critic} for it in previous]}
    # la liste corrigée appartient désormais au critique : il la relit lui-même au tour suivant
    return refine({**new, "findings": [{**it, "reviewed_by": critic} for it in kept]}, task=task, model=critic, schema=schema, files=files, ctx=ctx,
                  task_id=task_id, ask=ask, rounds=rounds, round_no=round_no + 1, critic=critic)
