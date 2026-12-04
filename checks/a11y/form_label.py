"""Champs de formulaire sans étiquette (RGAA 11.1, WCAG 1.3.1 / 4.1.2)."""
from core.contracts import Check

from checks.a11y._common import HTML_FILES, mk, parse_html

SKIP_TYPES = {"hidden", "submit", "button", "reset", "image"}


def _has_name(field, soup) -> bool:
    if field.get("aria-label", "").strip() or field.get("aria-labelledby") or field.get("title", "").strip():
        return True
    fid = field.get("id")
    if fid and soup.find("label", attrs={"for": fid}):
        return True
    return field.find_parent("label") is not None


def run(files, ctx):
    out = []
    for f in files:
        soup, lines = parse_html(ctx, f)
        for field in soup.find_all(["input", "select", "textarea"]):
            if field.name == "input" and field.get("type", "text").lower() in SKIP_TYPES:
                continue
            if _has_name(field, soup):
                continue
            ph = field.get("placeholder")
            fid = field.get("id")
            label_for = soup.find("label", attrs={"for": True})
            problem = (f"Champ « {field.get('name') or fid or field.name} » sans étiquette : "
                       + (f"le placeholder « {ph} » disparaît à la saisie et ne remplace pas un label"
                          if ph else "un lecteur d'écran l'annonce sans dire quoi saisir"))
            fix = (f'Ajouter <label for="{fid}">…</label>' if fid
                   else 'Ajouter un id au champ et un <label for="cet-id">…</label> visible')
            out.append(mk(CHECK, f, field.sourceline, lines, "majeure", problem, fix,
                          confidence=0.95 if label_for is None or not fid else 0.9))
    return out


CHECK = Check(id="a11y.form_label", axis="a11y", kind="static", applies_to=HTML_FILES,
              run=run, refs=["RGAA 11.1", "WCAG 1.3.1", "WCAG 4.1.2"])
