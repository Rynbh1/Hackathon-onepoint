"""Polices : Google Fonts distantes, trop de familles/graisses, TTF/OTF au lieu de WOFF2."""
import re

from core.contracts import Check

from checks.a11y._common import CSS_FILES, HTML_FILES, line_at, mk

GFONTS = re.compile(r"fonts\.googleapis\.com/css2?\?[^\"')\s]+")
FONT_FILE = re.compile(r"url\(\s*['\"]?([^'\")]+\.(?:ttf|otf|eot))", re.I)


def run_remote(files, ctx):
    out = []
    for f in files:
        text = ctx.read(f)
        lines = text.split("\n")
        for m in GFONTS.finditer(text):
            url = m.group(0)
            families = re.findall(r"family=([^&:]+)", url)
            ranges = re.findall(r"wght@([\d.;]+)", url)
            many = len(families) >= 3 or any(".." in r or r.count(";") >= 3 for r in ranges)
            detail = f"{len(families)} familles" + (" avec toutes les graisses (100..900)" if any(".." in r for r in ranges) else "")
            out.append(mk(REMOTE, f, line_at(text, m.start()), lines, "majeure" if many else "mineure",
                          f"Google Fonts chargées à distance ({detail}) : requêtes bloquantes vers un tiers et poids inutile",
                          "Héberger 1 ou 2 polices en WOFF2 avec seulement les graisses utilisées, ou une police système",
                          confidence=0.95))
    return out


def run_formats(files, ctx):
    out = []
    for fi in ctx.inventory["files"]:
        if fi["path"].lower().endswith((".ttf", ".otf", ".eot")):
            out.append(mk(FORMATS, fi["path"], None, None, "mineure",
                          f"Police {fi['path'].rsplit('.', 1)[-1].upper()} de {fi['size'] / 1024:.0f} Ko : 2 à 3 fois plus lourde qu'en WOFF2",
                          "Convertir en WOFF2 et ne garder que les glyphes utilisés (subset)", evidence=fi["path"]))
    for f in files:
        if not f.lower().endswith((".css", ".scss", ".less")):
            continue
        text = ctx.read(f)
        lines = text.split("\n")
        for m in FONT_FILE.finditer(text):
            if "woff" in text[max(0, m.start() - 300):m.end() + 300]:
                continue  # WOFF/WOFF2 déjà proposés dans la même @font-face
            out.append(mk(FORMATS, f, line_at(text, m.start()), lines, "mineure",
                          f"@font-face sert {m.group(1).rsplit('/', 1)[-1]} sans WOFF2",
                          "Servir la police en WOFF2 en premier dans src:"))
    return out


REMOTE = Check(id="green.web_fonts", axis="green", kind="static", applies_to=HTML_FILES + CSS_FILES,
               run=run_remote, refs=["RGESN"])
FORMATS = Check(id="green.font_format", axis="green", kind="static", applies_to=CSS_FILES, run=run_formats,
                refs=["RGESN"])
CHECKS = [REMOTE, FORMATS]
