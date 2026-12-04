"""Médias : vidéo en lecture automatique sans contrôle, iframe sans titre (RGAA 2.1, 4.10, 13.8)."""
from core.contracts import Check

from checks.a11y._common import HTML_FILES, mk, parse_html


def run_autoplay(files, ctx):
    out = []
    for f in files:
        soup, lines = parse_html(ctx, f)
        for t in soup.find_all(["video", "audio"]):
            if not t.has_attr("autoplay"):
                continue
            controls = t.has_attr("controls")
            out.append(mk(AUTO, f, t.sourceline, lines, "mineure" if controls else "majeure",
                          f"<{t.name}> en lecture automatique{'' if controls else ' sans contrôle'} : "
                          "contenu en mouvement impossible à mettre en pause (gêne les troubles de l'attention)",
                          f"Retirer autoplay, ou ajouter controls et un bouton pause visible"))
    return out


def run_iframe(files, ctx):
    out = []
    for f in files:
        soup, lines = parse_html(ctx, f)
        for t in soup.find_all("iframe"):
            if not t.get("title", "").strip() and not t.get("aria-label"):
                out.append(mk(IFR, f, t.sourceline, lines, "majeure",
                              "<iframe> sans title : le cadre est annoncé sans dire ce qu'il contient",
                              'Ajouter title="…" décrivant le contenu du cadre'))
    return out


AUTO = Check(id="a11y.media_autoplay", axis="a11y", kind="static", applies_to=HTML_FILES, run=run_autoplay,
             refs=["RGAA 13.8", "WCAG 2.2.2"])
IFR = Check(id="a11y.iframe_title", axis="a11y", kind="static", applies_to=HTML_FILES, run=run_iframe,
            refs=["RGAA 2.1", "WCAG 4.1.2"])
CHECKS = [AUTO, IFR]
