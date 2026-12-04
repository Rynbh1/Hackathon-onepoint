"""Requêtes coûteuses côté code (N+1, requêtes en boucle, SELECT * sans limite) — Claude, avec pré-filtre."""
import re
from pathlib import Path

from core.contracts import Check

from checks.a11y._common import CODE_FILES, ask_findings, lines_of, number

PROMPT = Path(__file__).resolve().parents[2] / "prompts" / "green_requetes.md"
LOOP = re.compile(r"\bfor\s*\(|\bwhile\s*\(|\.(forEach|map|filter|reduce)\(")
QUERY = re.compile(r"\bfetch\(|axios|\.(query|all|get|run|each|find\w*|exec|prepare)\(|SELECT\b|\$\.(ajax|get)", re.I)


def run(files, ctx):
    if ctx.mode == "local":
        return []  # N+1 et requêtes répétées : trop subtil pour le 4B, réservé à Claude (cloud, hybride)
    template = PROMPT.read_text(encoding="utf-8")
    out = []
    for f in files:
        text = ctx.read(f)
        if not (LOOP.search(text) and QUERY.search(text)) or len(text) > 60_000:
            continue
        prompt = template.replace("{file}", f).replace("{content}", number(lines_of(ctx, f)))
        out += ask_findings(CHECK, ctx, f, prompt)
    return out


CHECK = Check(id="green.requetes", axis="green", kind="llm_cloud", applies_to=CODE_FILES, run=run,
              prompt="green_requetes.md", refs=["RGESN"])
