"""Interface LLM — chemin A.

Signatures FIGÉES (ask, run_llm_check) ; les corps sont des stubs à remplacer.
"""
from __future__ import annotations

from pathlib import Path

from core.contracts import FINDINGS_SCHEMA, Finding

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


def ask(prompt: str, *, model: str, schema: dict | None = None, files: list[str] | None = None) -> dict:
    """Envoie un prompt au modèle (Ollama local ou Claude) et renvoie le JSON parsé.

    STUB : renvoie toujours {"findings": []} tant que le chemin A n'a pas livré.
    """
    return {"findings": []}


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
        answer = ctx.ask(prompt, model=model, schema=FINDINGS_SCHEMA, files=[rel])
        for item in answer.get("findings", []):
            try:
                findings.append(Finding(
                    axis=check.axis, check_id=check.id, file=rel,
                    line=int(item["line"]), evidence=str(item["evidence"]),
                    problem=str(item["problem"]), fix=str(item["fix"]),
                    severity=item["severity"], confidence=float(item.get("confidence", 0.5)),
                    refs=list(check.refs), source="local" if local else "claude",
                ))
            except (KeyError, TypeError, ValueError) as e:  # sortie LLM non fiable : item jeté
                ctx.emit(ctx.run_id, "llm_parse", check.id, "error", model=model, file=rel, error=repr(e))
    return findings
