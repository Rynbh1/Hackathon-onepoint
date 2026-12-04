"""Zoom bloqué par le viewport (RGAA 10.4, WCAG 1.4.4)."""
import re

from core.contracts import Check

from checks.a11y._common import HTML_FILES, mk, parse_html

MAX_SCALE = re.compile(r"maximum-scale\s*=\s*([\d.]+)")


def run(files, ctx):
    out = []
    for f in files:
        soup, lines = parse_html(ctx, f)
        for meta in soup.find_all("meta", attrs={"name": "viewport"}):
            content = meta.get("content", "").replace(" ", "").lower()
            m = MAX_SCALE.search(content)
            if "user-scalable=no" in content or "user-scalable=0" in content or (m and float(m.group(1)) < 2):
                out.append(mk(CHECK, f, meta.sourceline, lines, "majeure",
                              "Le viewport empêche le zoom : les malvoyants ne peuvent pas agrandir la page sur mobile",
                              'Utiliser <meta name="viewport" content="width=device-width, initial-scale=1">'))
    return out


CHECK = Check(id="a11y.zoom", axis="a11y", kind="static", applies_to=HTML_FILES, run=run,
              refs=["RGAA 10.4", "WCAG 1.4.4"])
