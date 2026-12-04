"""Check statique exemple : <img> sans attribut alt (RGAA 1.1, WCAG 1.1.1). Sert de modèle."""
import re

from core.contracts import Check

from checks.a11y._common import lines_of, mk

# [^<>{}] traverse les retours à la ligne : les balises sur plusieurs lignes sont couvertes
# <%…%> (EJS) et {…} (JSX) peuvent contenir « > » ; alternatives disjointes, sinon retour arrière exponentiel
TAG = r"(?:<%(?:[^%]|%(?!>))*%>|\{(?:[^{}]|\{[^{}]*\})*\}|<(?!%)|[^<>{}])*"
IMG_NO_ALT = re.compile(rf"<img\b(?!{TAG}\balt\s*=){TAG}>", re.IGNORECASE)


def run(files, ctx):
    return [
        mk(CHECK, f, line, lines_of(ctx, f), "majeure",
           "Image sans attribut alt : aucune alternative textuelle pour les lecteurs d'écran",
           'Ajouter alt="description utile", ou alt="" si l\'image est purement décorative',
           evidence=text)
        for f, line, text in ctx.grep(IMG_NO_ALT, files)
    ]


CHECK = Check(
    id="a11y.img_alt", axis="a11y", kind="static",
    applies_to=["*.html", "*.htm", "*.ejs", "*.jsx", "*.tsx"],
    run=run, refs=["RGAA 1.1", "WCAG 1.1.1"],
)
