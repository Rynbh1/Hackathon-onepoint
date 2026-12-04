"""Dépendances obèses (jQuery, moment, lodash, Bootstrap, Font Awesome) comparées à leur usage réel."""
import json
import re

from core.contracts import Check

from checks.a11y._common import mk

# nom affiché, motif de déclaration (package.json / URL), motif d'usage, poids minifié approximatif
LIBS = {
    "jquery": ("jQuery", r"jquery", r"\$\(|\$\.\w+\(|jQuery\(", "≈ 87 Ko"),
    "moment": ("Moment.js", r"moment", r"\bmoment\(", "≈ 70 Ko, ≈ 290 Ko avec les locales"),
    "lodash": ("Lodash", r"lodash", r"\b_\.\w+\(|from ['\"]lodash", "≈ 72 Ko"),
    "bootstrap": ("Bootstrap", r"bootstrap", r"class(Name)?=[\"'][^\"']*\b(col-\w+|btn|navbar|modal|row|container|card|form-control)\b|data-toggle=|\.modal\(|\.collapse\(", "≈ 160 Ko CSS + JS"),
    "font-awesome": ("Font Awesome", r"font-?awesome|fortawesome", r"\bfa-[a-z]", "≈ 100 Ko CSS + 300 Ko de polices"),
}
SOURCES = (".js", ".mjs", ".jsx", ".ts", ".tsx", ".html", ".htm", ".ejs", ".vue")
DECL_FILES = (".html", ".htm", ".ejs", ".js", ".jsx", ".ts", ".tsx", ".css")


def run(files, ctx):
    max_uses = CHECK.params["max_uses"]
    texts = {fi["path"]: ctx.read(fi["path"]) for fi in ctx.inventory["files"]
             if not fi["binary"] and fi["path"].lower().endswith(SOURCES + (".json", ".css")) and fi["size"] < 2_000_000}
    out = []
    for key, (label, decl_rx, use_rx, weight) in LIBS.items():
        decl = None  # (fichier, ligne)
        pkg_rx = re.compile(rf"^\s*\"(@[\w-]+/)?{decl_rx}[\w.-]*\"\s*:", re.I)
        url_rx = re.compile(rf"(src|href)=[\"'][^\"']*{decl_rx}[^\"']*[\"']|(import|require)\s*\(?\s*[^;\n]*['\"][^'\"]*{decl_rx}", re.I)
        for path, text in texts.items():
            lib_file = re.search(decl_rx, path.rsplit("/", 1)[-1], re.I)
            if lib_file:
                continue  # le fichier de la lib elle-même
            rx = pkg_rx if path.endswith("package.json") else url_rx if path.lower().endswith(DECL_FILES) else None
            if rx is None:
                continue
            for i, line in enumerate(text.split("\n"), 1):
                if rx.search(line):
                    decl = decl or (path, i, text.split("\n"))
                    break
        if not decl:
            continue
        uses = sum(len(re.findall(use_rx, t)) for p, t in texts.items()
                   if p.lower().endswith(SOURCES) and not re.search(decl_rx, p.rsplit("/", 1)[-1], re.I))
        if uses > max_uses:
            continue
        path, n, lines = decl
        out.append(mk(CHECK, path, n, lines, "majeure" if uses <= max_uses // 2 else "mineure",
                      f"{label} ({weight}) chargé pour {uses} usage(s) trouvé(s) dans le code",
                      f"Retirer {label} et le remplacer par du JavaScript/CSS natif"
                      + (" (Intl.DateTimeFormat pour les dates)" if key == "moment" else "")
                      + (" (querySelector, fetch, classList)" if key == "jquery" else "")
                      + (" (SVG inline pour les quelques icônes)" if key == "font-awesome" else ""),
                      confidence=0.85, effort="M" if uses <= 3 else "L"))
    return out


CHECK = Check(id="green.heavy_deps", axis="green", kind="static", applies_to=["*"], run=run,
              params={"max_uses": 10}, refs=["RGESN"])
