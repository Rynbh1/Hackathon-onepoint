"""Check statique exemple : <img> sans attribut alt (RGAA 1.1, WCAG 1.1.1). Sert de modèle."""
import re

from core.contracts import Check, Finding

# [^>]* traverse les retours à la ligne : les balises sur plusieurs lignes sont couvertes
IMG_NO_ALT = re.compile(r"<img\b(?![^>]*\balt\s*=)[^>]*>", re.IGNORECASE)


def run(files, ctx):
    return [
        Finding(
            axis=CHECK.axis, check_id=CHECK.id, severity="majeure",
            file=f, line=line, evidence=text,
            problem="Image sans attribut alt : aucune alternative textuelle pour les lecteurs d'écran",
            fix='Ajouter alt="description utile", ou alt="" si l\'image est purement décorative',
            refs=list(CHECK.refs),
        )
        for f, line, text in ctx.grep(IMG_NO_ALT, files)
    ]


CHECK = Check(
    id="a11y.img_alt", axis="a11y", kind="static",
    applies_to=["*.html", "*.htm", "*.ejs", "*.jsx", "*.tsx"],
    run=run, refs=["RGAA 1.1", "WCAG 1.1.1"],
)
