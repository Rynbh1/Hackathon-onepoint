"""Scripts bloquants et ressources tierces (RGESN 6.x)."""
from core.contracts import Check

from checks.a11y._common import HTML_FILES, mk, parse_html


def _external(url: str) -> bool:
    return url.startswith(("http://", "https://", "//"))


def run(files, ctx):
    out = []
    for f in files:
        soup, lines = parse_html(ctx, f)
        head = soup.find("head")
        if head is None:
            continue
        for s in head.find_all("script", src=True):
            if s.has_attr("defer") or s.has_attr("async") or s.get("type") == "module":
                continue
            src = s["src"]
            out.append(mk(CHECK, f, s.sourceline, lines, "mineure",
                          f"Script {'tiers ' if _external(src) else ''}« {src.rsplit('/', 1)[-1][:50]} » bloquant dans le <head> : "
                          "l'affichage attend son téléchargement",
                          "Ajouter defer (ou le charger en fin de <body>), et l'héberger soi-même s'il est tiers",
                          confidence=0.9))
    return out


CHECK = Check(id="green.blocking_scripts", axis="green", kind="static", applies_to=HTML_FILES, run=run,
              refs=["RGESN"])
