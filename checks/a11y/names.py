"""Nom accessible : liens/boutons vides, intitulés de lien génériques (RGAA 6.1, 6.2, 11.9)."""
import re

from core.contracts import Check

from checks.a11y._common import HTML_FILES, mk, parse_html

GENERIC = re.compile(r"^(cliquez|clique|click)( ici)?|^ici$|^(en )?savoir plus$|^lire la suite$|^plus$|^voir$|^lien$|^here$|^more$|^read more$", re.I)


def _name(t) -> str:
    for attr in ("aria-label", "title"):
        if t.get(attr, "").strip():
            return t[attr].strip()
    if t.get("aria-labelledby"):
        return "labelledby"
    text = t.get_text(" ", strip=True)
    if text:
        return text
    for img in t.find_all("img"):
        if img.get("alt", "").strip():
            return img["alt"].strip()
    for svg in t.find_all("svg"):
        if svg.find("title") or svg.get("aria-label"):
            return "svg"
    if t.name == "input":
        return t.get("value", "")
    return ""


def run_empty(files, ctx):
    out = []
    for f in files:
        soup, lines = parse_html(ctx, f)
        for t in soup.find_all(["a", "button"]):
            if t.name == "a" and not t.get("href"):
                continue
            if t.get("aria-hidden") == "true" or _name(t):
                continue
            icon = t.find(["i", "svg", "img", "span"])
            kind = "Lien" if t.name == "a" else "Bouton"
            out.append(mk(EMPTY, f, t.sourceline, lines, "majeure",
                          f"{kind} sans nom accessible{' (icône seule)' if icon else ''} : un lecteur d'écran annonce juste « {kind.lower()} »",
                          f'Ajouter un texte visible ou aria-label="…" sur le <{t.name}>, et aria-hidden="true" sur l\'icône'))
    return out


def run_generic(files, ctx):
    out = []
    for f in files:
        soup, lines = parse_html(ctx, f)
        for a in soup.find_all("a", href=True):
            text = a.get_text(" ", strip=True)
            if text and GENERIC.search(text) and not a.get("aria-label") and not a.get("title"):
                out.append(mk(GEN, f, a.sourceline, lines, "mineure",
                              f"Lien « {text} » : hors contexte (liste des liens), on ne sait pas où il mène",
                              "Rédiger un intitulé explicite, ex. « Lire l'article sur … »", confidence=0.9))
    return out


EMPTY = Check(id="a11y.empty_name", axis="a11y", kind="static", applies_to=HTML_FILES, run=run_empty,
              refs=["RGAA 6.2", "RGAA 11.9", "WCAG 2.4.4", "WCAG 4.1.2"])
GEN = Check(id="a11y.generic_link", axis="a11y", kind="static", applies_to=HTML_FILES, run=run_generic,
            refs=["RGAA 6.1", "WCAG 2.4.4"])
CHECKS = [EMPTY, GEN]
