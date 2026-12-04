"""Interface LLM — chemin A.

Signatures FIGÉES : ask() et run_llm_check(). ask() accepte en plus `ctx` et `task_id`,
optionnels : audit.py lie ctx une fois pour toutes, donc les checks appellent juste ctx.ask(...).
"""
from __future__ import annotations

import copy
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import memory
from core.contracts import FINDINGS_SCHEMA, Finding, Task

from . import claude, critique as _critique, ollama

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
CLAUDE_ALIASES = ("sonnet", "opus", "haiku", "fable")
FILE_WORKERS = 8  # fichiers d'un check traités en parallèle ; chaque backend plafonne ses propres appels
LOCAL_MAX_CHARS = ollama.NUM_CTX * 2  # code dense ≈ 2 caractères/token : au-delà, Ollama tronquerait en silence
NUM_PREFIX = re.compile(r"^\s*\d+:\s?")  # le 4B recopie parfois le numéro de ligne qu'on lui montre
# tâche à plusieurs fichiers : chaque constat dit aussi de quel fichier il parle
GROUP_SCHEMA = copy.deepcopy(FINDINGS_SCHEMA)
GROUP_SCHEMA["properties"]["findings"]["items"]["properties"]["file"] = {"type": "string"}
GROUP_SCHEMA["properties"]["findings"]["items"]["required"].append("file")
GROUP_NOTE = ("\n\nCette tâche couvre plusieurs fichiers, chacun précédé de « === chemin === ». "
              "Pour chaque constat, donne aussi \"file\" : ce chemin exact.")


class LLMError(RuntimeError):
    """Le backend n'a pas répondu : injoignable, timeout, erreur API ou JSON invalide deux fois."""


def is_claude(model: str) -> bool:
    return model in CLAUDE_ALIASES or model.startswith("claude")


def ask(prompt: str, *, model: str, schema: dict | None = None, files: list[str] | None = None,
        ctx=None, task_id: str = "", critique: int | None = None) -> dict:
    """Envoie un prompt et renvoie le JSON parsé. Lève LLMError en cas d'échec.

    - Modèle Claude (sonnet, opus, haiku, claude-*) : `claude -p`, Read/Grep/Glob sur ctx.repo.
      `files` (relatifs à ctx.repo) lui sont listés pour qu'il les ouvre.
    - Sinon : Ollama (ex. qwen3.5:4b). Tout doit être dans le prompt.
    - ctx fournit la config, le dépôt et le run_id : chaque appel écrit tokens, temps et coût
      dans events.jsonl (stage "llm").
    - Sortie mal formée : un second essai. Backend injoignable ou timeout : échec immédiat.
    - Mémoire (memory/) : même prompt, même modèle, mêmes fichiers inchangés -> la réponse déjà
      obtenue est relue sans appel (stage "memory" dans events.jsonl). Les échecs ne sont jamais mémorisés.
    - Autocritique (llm/critique.py) : une réponse à constats est relue par le même modèle, `critique` tours
      au plus (défaut : config self_critique.rounds), jusqu'au point fixe ; relue par critic_model().
    """
    answer = _ask_once(prompt, model=model, schema=schema, files=files, ctx=ctx, task_id=task_id)
    rounds = critique_rounds(model, schema, ctx) if critique is None else critique
    if rounds > 0 and ctx:
        answer = _critique.refine(answer, task=prompt, model=model, schema=schema, files=files, ctx=ctx,
                                  task_id=task_id, ask=ask, rounds=rounds, critic=critic_model(model, ctx))
    return answer


def critic_model(model: str, ctx) -> str:
    """Qui relit la réponse de `model` : lui-même (same), Claude pour le 4B (cloud), ou un modèle nommé."""
    critic = str((ctx.config.get("self_critique") or {}).get("critic", "same"))
    if critic == "same" or ctx.mode == "local":  # local : jamais de cloud
        return model
    if critic == "cloud":
        return model if is_claude(model) else ctx.config["models"]["cloud"]
    return critic


def critique_rounds(model: str, schema: dict | None, ctx) -> int:
    """Tours d'autocritique pour cet appel : seulement les réponses à constats, backends choisis."""
    cfg = (ctx.config.get("self_critique") or {}) if ctx else {}
    rounds = int(cfg.get("rounds", 0) or 0)
    findings_shaped = bool(schema) and "findings" in (schema.get("properties") or {})
    backend = "claude" if is_claude(model) else "ollama"
    return rounds if findings_shaped and backend in cfg.get("backends", ["ollama", "claude"]) else 0


def _ask_once(prompt: str, *, model: str, schema: dict | None, files: list[str] | None, ctx, task_id: str) -> dict:
    """Un appel (ou une réponse relue en mémoire), sans autocritique."""
    config = ctx.config if ctx else {}
    repo = ctx.repo if ctx else None
    backend = "claude" if is_claude(model) else "ollama"
    if backend == "claude" and files and repo:
        prompt += f"\n\nFichiers concernés (racine {repo}) :\n" + "\n".join(f"- {f}" for f in files)

    mem = memory.get(ctx.run_id) if ctx else None
    key = mem.answer_key(backend, model, schema, prompt, files) if mem else ""
    if key:
        recalled = mem.recall_answer(key)
        if recalled is not None:
            ctx.emit(ctx.run_id, "memory", task_id, "hit", model=model, backend=backend, key=key[:12])
            return recalled

    started = time.monotonic()
    usage, error, attempt = {}, None, 0
    for attempt in (1, 2):
        try:
            if backend == "claude":
                answer, usage = claude.run(prompt, model, schema, repo)
            else:
                answer, usage = ollama.chat(prompt, model, schema, config.get("ollama_url"))
            if not isinstance(answer, dict):
                raise ValueError(f"réponse JSON non objet : {str(answer)[:100]}")
            error = None
            break
        except ValueError as e:  # sortie mal formée : on réessaie une fois
            error = e
        except Exception as e:  # injoignable, timeout, erreur API : réessayer ne sert à rien
            error = e
            break

    if ctx:
        ctx.emit(ctx.run_id, "llm", task_id, "error" if error else "ok", model=model,
                 tokens_in=usage.get("tokens_in", 0), tokens_out=usage.get("tokens_out", 0),
                 ms=usage.get("ms") or int((time.monotonic() - started) * 1000), backend=backend,
                 cost_usd=usage.get("cost_usd", 0.0), attempts=attempt,
                 **({"error": repr(error)[:300]} if error else {}))
    if error:
        raise LLMError(f"{backend}/{model} : {error!r}") from error
    if key:
        mem.store_answer(key, answer, model=model, backend=backend, task_id=task_id, files=list(files or []))
    return answer


def route(check, n_lines: int, n_chars: int, ctx) -> str:
    """Le modèle qui traite ce check sur ce fichier.

    - local / cloud : le mode impose le backend ; check.model n'est pris que s'il est de ce backend.
    - hybride : check.model s'il est fixé ; sinon Claude pour les checks llm_cloud et les fichiers
      trop longs pour le 4B, le 4B pour tout le reste.
    """
    models, pinned = ctx.config["models"], check.model
    if ctx.mode == "local":
        return pinned if pinned and not is_claude(pinned) else models["local"]
    if ctx.mode == "cloud":
        return pinned if pinned and is_claude(pinned) else models["cloud"]
    if pinned:
        return pinned
    too_long = n_lines > ctx.config["limits"]["local_max_lines"] or n_chars > LOCAL_MAX_CHARS
    return models["cloud"] if check.kind == "llm_cloud" or too_long else models["local"]


def evidence_at(evidence: str, line: int, lines: list[str], slack: int = 3) -> bool:
    """L'extrait cité est-il dans le fichier à line ± slack ? Espaces ignorés, extrait partiel accepté."""
    ev = " ".join(NUM_PREFIX.sub("", evidence).split())
    window = " ".join(" ".join(lines[max(line - 1 - slack, 0): max(line + slack, 0)]).split())
    return bool(ev) and ev in window


def doubt(items: list, lines: list[str], confidence_min: float) -> str:
    """Raison d'escalader la réponse du 4B vers Claude, ou "" si elle est crédible.

    La sévérité n'est pas un critère ici : le vérificateur (chemin D) relit déjà critiques et majeures.
    Réponse déjà relue par Claude (autocritique, critic: cloud) : pas d'escalade, Claude a déjà tranché.
    """
    if items and all(isinstance(it, dict) and is_claude(str(it.get("reviewed_by", ""))) for it in items):
        return ""
    for it in items:
        try:
            if float(it["confidence"]) < confidence_min:
                return f"confiance {it['confidence']} < {confidence_min} (ligne {it['line']})"
            if not evidence_at(str(it["evidence"]), int(it["line"]), lines):
                return f"preuve absente à la ligne {it['line']} ± 3"
        except (KeyError, TypeError, ValueError):
            return "constat mal formé"
    return ""


def run_llm_check(check, files: list[str], ctx) -> list[Finding]:
    """Un appel LLM par fichier (signature figée). Le pipeline passe par run_tasks() et le planificateur."""
    return run_tasks(check, [Task(id=f"{check.id}#{i}", check_id=check.id, files=[f]) for i, f in enumerate(files)], ctx)


def run_tasks(check, tasks: list[Task], ctx) -> list[Finding]:
    """Tâches d'un check à prompt, en parallèle.

    Un fichier : modèle choisi par route(), cascade par doubt(). Plusieurs fichiers (check inter-fichiers) :
    un seul appel Claude qui les voit tous ; en mode local, ils sont repris un par un.
    """
    template = (PROMPTS_DIR / check.prompt).read_text(encoding="utf-8")

    def one(task: Task) -> list[Finding]:
        if len(task.files) > 1 and ctx.mode != "local":
            return _check_group(check, template, task.files, ctx)
        return [f for rel in task.files for f in _check_file(check, template, rel, ctx)]

    with ThreadPoolExecutor(FILE_WORKERS) as pool:
        per_task = list(pool.map(one, tasks))
    return [f for found in per_task for f in found]


def _numbered(lines: list[str]) -> str:
    return "\n".join(f"{i}: {line}" for i, line in enumerate(lines, 1))


def _cloud_model(check, ctx) -> str:
    return check.model if check.model and is_claude(check.model) else ctx.config["models"]["cloud"]


def _check_group(check, template: str, files: list[str], ctx) -> list[Finding]:
    content = "\n\n".join(f"=== {rel} ===\n" + _numbered(ctx.read(rel).split("\n")) for rel in files)
    prompt = template.replace("{file}", ", ".join(files)).replace("{content}", content) + GROUP_NOTE
    model = _cloud_model(check, ctx)
    try:
        items = ctx.ask(prompt, model=model, schema=GROUP_SCHEMA, files=files, task_id=check.id).get("findings", [])
    except LLMError:  # déjà tracé dans events.jsonl
        return []
    return _to_findings(items, check, files, model, ctx)


def _check_file(check, template: str, rel: str, ctx) -> list[Finding]:
    lines = ctx.read(rel).split("\n")
    numbered = _numbered(lines)
    # str.replace et pas .format : le code audité contient des accolades
    prompt = template.replace("{file}", rel).replace("{content}", numbered)
    model = route(check, len(lines), len(numbered), ctx)

    def call(m: str) -> list:
        return ctx.ask(prompt, model=m, schema=FINDINGS_SCHEMA, files=[rel], task_id=check.id).get("findings", [])

    items, reason = [], ""
    try:
        items = call(model)
        if ctx.mode == "hybride" and not is_claude(model):
            reason = doubt(items, lines, ctx.config["limits"]["confidence_min"])
    except LLMError:  # déjà tracé dans events.jsonl
        if ctx.mode != "hybride" or is_claude(model):
            return []
        reason = "échec du 4B"
    if reason:  # cascade : Claude refait la tâche et sa réponse remplace celle du 4B
        cloud = _cloud_model(check, ctx)
        ctx.emit(ctx.run_id, "cascade", check.id, model=cloud, file=rel, reason=reason)
        try:
            items, model = call(cloud), cloud
        except LLMError:
            pass  # on garde la réponse du 4B : le vérificateur (chemin D) tranchera
    return _to_findings(items, check, [rel], model, ctx)


def _to_findings(items: list, check, files: list[str], model: str, ctx) -> list[Finding]:
    findings = []
    for item in items:
        try:
            rel = files[0] if len(files) == 1 else str(item["file"])
            if rel not in files:
                raise ValueError(f"fichier hors de la tâche : {rel[:100]}")
            findings.append(Finding(
                axis=check.axis, check_id=check.id, file=rel,
                line=int(item["line"]), evidence=NUM_PREFIX.sub("", str(item["evidence"])).strip(),
                problem=str(item["problem"]), fix=str(item["fix"]),
                severity=item["severity"], confidence=float(item.get("confidence", 0.5)),
                refs=list(check.refs), source="claude" if is_claude(model) else "local",
            ))
        except (KeyError, TypeError, ValueError) as e:  # sortie LLM non fiable : item jeté
            ctx.emit(ctx.run_id, "llm_parse", check.id, "error", model=model, file=",".join(files), error=repr(e))
    return findings
