"""Interface LLM — chemin A.

Signatures FIGÉES : ask() et run_llm_check(). ask() accepte en plus `ctx` et `task_id`,
optionnels : audit.py lie ctx une fois pour toutes, donc les checks appellent juste ctx.ask(...).
"""
from __future__ import annotations

import time
from pathlib import Path

from core.contracts import FINDINGS_SCHEMA, Finding

from . import claude, ollama

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
CLAUDE_ALIASES = ("sonnet", "opus", "haiku", "fable")


class LLMError(RuntimeError):
    """Le backend n'a pas répondu : injoignable, timeout, erreur API ou JSON invalide deux fois."""


def is_claude(model: str) -> bool:
    return model in CLAUDE_ALIASES or model.startswith("claude")


def ask(prompt: str, *, model: str, schema: dict | None = None, files: list[str] | None = None,
        ctx=None, task_id: str = "") -> dict:
    """Envoie un prompt et renvoie le JSON parsé. Lève LLMError en cas d'échec.

    - Modèle Claude (sonnet, opus, haiku, claude-*) : `claude -p`, Read/Grep/Glob sur ctx.repo.
      `files` (relatifs à ctx.repo) lui sont listés pour qu'il les ouvre.
    - Sinon : Ollama (ex. qwen3.5:4b). Tout doit être dans le prompt.
    - ctx fournit la config, le dépôt et le run_id : chaque appel écrit tokens, temps et coût
      dans events.jsonl (stage "llm").
    - Sortie mal formée : un second essai. Backend injoignable ou timeout : échec immédiat.
    """
    config = ctx.config if ctx else {}
    repo = ctx.repo if ctx else None
    backend = "claude" if is_claude(model) else "ollama"
    if backend == "claude" and files and repo:
        prompt += f"\n\nFichiers concernés (racine {repo}) :\n" + "\n".join(f"- {f}" for f in files)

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
                 ms=int((time.monotonic() - started) * 1000), backend=backend,
                 cost_usd=usage.get("cost_usd", 0.0), attempts=attempt,
                 **({"error": repr(error)[:300]} if error else {}))
    if error:
        raise LLMError(f"{backend}/{model} : {error!r}") from error
    return answer


def run_llm_check(check, files: list[str], ctx) -> list[Finding]:
    """Exécution naïve d'un check à prompt : 1 fichier = 1 appel.

    Le chemin A la remplace (planificateur, routeur, cascade vers Claude).
    """
    template = (PROMPTS_DIR / check.prompt).read_text(encoding="utf-8")
    local = check.kind == "llm_local"
    model = check.model or ctx.config["models"]["local" if local else "cloud"]
    findings = []
    for rel in files:
        numbered = "\n".join(f"{i}: {line}" for i, line in enumerate(ctx.read(rel).split("\n"), 1))
        # str.replace et pas .format : le code audité contient des accolades
        prompt = template.replace("{file}", rel).replace("{content}", numbered)
        try:
            answer = ctx.ask(prompt, model=model, schema=FINDINGS_SCHEMA, files=[rel], task_id=check.id)
        except LLMError:  # déjà tracé dans events.jsonl ; la cascade (étape 2) escaladera
            continue
        for item in answer.get("findings", []):
            try:
                findings.append(Finding(
                    axis=check.axis, check_id=check.id, file=rel,
                    line=int(item["line"]), evidence=str(item["evidence"]),
                    problem=str(item["problem"]), fix=str(item["fix"]),
                    severity=item["severity"], confidence=float(item.get("confidence", 0.5)),
                    refs=list(check.refs), source="claude" if is_claude(model) else "local",
                ))
            except (KeyError, TypeError, ValueError) as e:  # sortie LLM non fiable : item jeté
                ctx.emit(ctx.run_id, "llm_parse", check.id, "error", model=model, file=rel, error=repr(e))
    return findings
