"""outline:none sans indicateur de focus de remplacement (RGAA 10.7, WCAG 2.4.7)."""
import re

from core.contracts import Check

from checks.a11y._common import CSS_FILES, line_at, mk

COMMENT = re.compile(r"/\*.*?\*/", re.S)
RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
NO_OUTLINE = re.compile(r"\boutline\s*:\s*(none|0)\b", re.I)
REPLACEMENT = re.compile(r"\b(box-shadow|border(-\w+)?|outline-(style|color|width|offset)|text-decoration|background)\s*:", re.I)


def run(files, ctx):
    out = []
    for f in files:
        raw = ctx.read(f)
        text = COMMENT.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), raw)
        lines = raw.split("\n")
        for m in RULE.finditer(text):
            body = m.group(2)
            o = NO_OUTLINE.search(body)
            if not o or REPLACEMENT.search(body):
                continue
            sel = " ".join(m.group(1).split())
            focus = ":focus" in sel
            out.append(mk(CHECK, f, line_at(text, m.start(2) + o.start()), lines, "majeure",
                          f"« {sel} » supprime le contour de focus sans le remplacer : on ne voit plus où est le clavier",
                          "Supprimer outline:none, ou le remplacer par :focus-visible { outline: 2px solid … }",
                          confidence=0.95 if focus else 0.75))
    return out


CHECK = Check(id="a11y.focus_outline", axis="a11y", kind="static", applies_to=CSS_FILES, run=run,
              refs=["RGAA 10.7", "WCAG 2.4.7"])
