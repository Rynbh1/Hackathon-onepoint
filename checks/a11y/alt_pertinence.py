"""Pertinence des textes alternatifs (RGAA 1.3) — question fermée au modèle local.

Pré-filtre en code : on n'envoie que les lignes des <img> qui ont un alt non vide.
"""
import re

from core.contracts import Check

from checks.a11y._common import HTML_FILES, JSX_FILES, ask_findings, parse_html
from pathlib import Path

# On n'interroge le 4B que sur les alt suspects : un alt long et descriptif est presque toujours bon,
# et le 4B le signale à tort (mesuré sur audit-01).
SUSPECT = re.compile(r"\.(png|jpe?g|gif|svg|webp|avif)\b|^(image|photo|img|picture|logo|icone?|icon|banni[eè]re|"
                     r"visuel|illustration|test|todo|alt|sans titre|untitled)\b|^(image|photo) d[e']", re.I)


def _suspect(alt: str) -> bool:
    return bool(SUSPECT.search(alt.strip())) or len(alt.split()) <= 1


PROMPT = Path(__file__).resolve().parents[2] / "prompts" / "a11y_alt_pertinence.md"


def run(files, ctx):
    template = PROMPT.read_text(encoding="utf-8")
    out = []
    for f in files:
        soup, lines = parse_html(ctx, f)
        keep = {img.sourceline for img in soup.find_all("img") if img.get("alt", "").strip() and _suspect(img["alt"])}
        if not keep:
            continue
        prompt = template.replace("{file}", f).replace("{content}", "\n".join(
            f"{n}: {lines[n - 1].strip()}" for n in sorted(keep)))
        out += ask_findings(CHECK, ctx, f, prompt)
    return out


CHECK = Check(id="a11y.alt_pertinence", axis="a11y", kind="llm_local", applies_to=HTML_FILES + JSX_FILES,
              run=run, prompt="a11y_alt_pertinence.md", refs=["RGAA 1.3", "WCAG 1.1.1"])
