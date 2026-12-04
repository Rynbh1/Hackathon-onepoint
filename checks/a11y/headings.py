"""Hiérarchie des titres : niveau sauté, plusieurs h1, pas de h1 (RGAA 9.1, WCAG 1.3.1)."""
from core.contracts import Check

from checks.a11y._common import HTML_FILES, has_html_root, mk, parse_html


def run(files, ctx):
    out = []
    for f in files:
        soup, lines = parse_html(ctx, f)
        heads = soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])
        prev = None
        for h in heads:
            level = int(h.name[1])
            if prev is not None and level > prev + 1:
                out.append(mk(CHECK, f, h.sourceline, lines, "mineure",
                              f"Titre <{h.name}> « {h.get_text(strip=True)[:40]} » après un <h{prev}> : "
                              f"le niveau h{prev + 1} est sauté, la navigation par titres devient incohérente",
                              f"Remplacer par <h{prev + 1}> (et ajuster le style en CSS si besoin)"))
            prev = level
        h1s = [h for h in heads if h.name == "h1"]
        for h in h1s[1:]:
            out.append(mk(CHECK, f, h.sourceline, lines, "mineure",
                          f"Plusieurs <h1> dans la page ({len(h1s)}) : le titre principal est ambigu",
                          "Garder un seul <h1> par page et passer les autres en <h2>", confidence=0.8))
        if has_html_root(soup) and soup.find("body") and not h1s and heads:
            h = heads[0]
            out.append(mk(CHECK, f, h.sourceline, lines, "mineure",
                          "La page n'a aucun <h1> : pas de titre principal pour les lecteurs d'écran",
                          f"Transformer ce premier titre en <h1>", confidence=0.9))
    return out


CHECK = Check(id="a11y.headings", axis="a11y", kind="static", applies_to=HTML_FILES,
              run=run, refs=["RGAA 9.1", "WCAG 1.3.1"])
