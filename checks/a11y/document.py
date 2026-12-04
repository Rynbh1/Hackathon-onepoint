"""Structure du document : lang, title, id dupliqués (RGAA 8.2, 8.3, 8.5)."""
from collections import Counter

from core.contracts import Check

from checks.a11y._common import HTML_FILES, mk, parse_html


def run_lang(files, ctx):
    out = []
    for f in files:
        soup, lines = parse_html(ctx, f)
        html = soup.find("html")
        if html is not None and not html.get("lang", "").strip():
            out.append(mk(LANG, f, html.sourceline, lines, "majeure",
                          "Langue de la page non déclarée : les lecteurs d'écran prononcent le texte avec la mauvaise voix",
                          'Ajouter <html lang="fr">'))
    return out


def run_title(files, ctx):
    out = []
    for f in files:
        soup, lines = parse_html(ctx, f)
        head = soup.find("head")
        if head is None:
            continue
        title = head.find("title")
        if title is None or not title.get_text(strip=True):
            n = (title or head).sourceline
            out.append(mk(TITLE, f, n, lines, "majeure",
                          "Page sans <title> : l'onglet et l'historique ne disent pas de quelle page il s'agit",
                          "Ajouter un <title> unique et descriptif dans le <head>"))
    return out


def run_ids(files, ctx):
    out = []
    for f in files:
        soup, lines = parse_html(ctx, f)
        tags = [t for t in soup.find_all(attrs={"id": True}) if "<%" not in t["id"] and "{{" not in t["id"]]
        counts = Counter(t["id"] for t in tags)
        seen = set()
        for t in tags:
            if counts[t["id"]] > 1 and t["id"] in seen:
                out.append(mk(IDS, f, t.sourceline, lines, "mineure",
                              f"id « {t['id']} » utilisé {counts[t['id']]} fois : labels et ARIA pointent vers le mauvais élément",
                              "Rendre chaque id unique dans la page"))
            seen.add(t["id"])
    return out


LANG = Check(id="a11y.lang", axis="a11y", kind="static", applies_to=HTML_FILES, run=run_lang,
             refs=["RGAA 8.3", "WCAG 3.1.1"])
TITLE = Check(id="a11y.title", axis="a11y", kind="static", applies_to=HTML_FILES, run=run_title,
              refs=["RGAA 8.5", "WCAG 2.4.2"])
IDS = Check(id="a11y.duplicate_id", axis="a11y", kind="static", applies_to=HTML_FILES, run=run_ids,
            refs=["RGAA 8.2", "WCAG 4.1.1"])
CHECKS = [LANG, TITLE, IDS]
