"""Images : poids, formats anciens, vidéo lourde en lecture auto (RGESN, 115 bonnes pratiques Green IT)."""
from core.contracts import Check

from checks.a11y._common import HTML_FILES, mk, parse_html

RASTER = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".avif")
OLD = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff")


def _images(ctx):
    return [f for f in ctx.inventory["files"] if f["path"].lower().endswith(RASTER)]


def run_weight(files, ctx):
    max_kb, warn_kb = WEIGHT.params["max_kb"], WEIGHT.params["warn_kb"]
    out = []
    for img in _images(ctx):
        kb = img["size"] / 1024
        if kb <= warn_kb:
            continue
        sev = "majeure" if kb > max_kb else "mineure"
        fmt = "" if img["path"].lower().endswith((".webp", ".avif")) else ", convertir en WebP/AVIF"
        out.append(mk(WEIGHT, img["path"], None, None, sev,
                      f"Image de {kb:,.0f} Ko (seuil {max_kb} Ko) : chaque visite la retélécharge".replace(",", " "),
                      f"Redimensionner à la taille d'affichage{fmt}, compresser (viser < 200 Ko), servir un srcset",
                      evidence=img["path"]))
    return out


def run_format(files, ctx):
    fmt_kb, max_kb = FORMAT.params["min_kb"], WEIGHT.params["warn_kb"]
    out = []
    for img in _images(ctx):
        p, kb = img["path"], img["size"] / 1024
        low = p.lower()
        if low.endswith((".bmp", ".tif", ".tiff")) or (low.endswith(".gif") and kb > fmt_kb) or (
                low.endswith(OLD) and fmt_kb < kb <= max_kb):
            out.append(mk(FORMAT, p, None, None, "mineure",
                          f"Image {low.rsplit('.', 1)[-1].upper()} de {kb:.0f} Ko : format ancien, 30 à 50 % plus lourd que WebP/AVIF",
                          "Convertir en WebP ou AVIF (ou SVG pour un logo/pictogramme)", evidence=p))
    return out


def run_video(files, ctx):
    out = []
    for f in files:
        soup, lines = parse_html(ctx, f)
        for v in soup.find_all("video"):
            if v.has_attr("autoplay"):
                src = v.get("src") or (v.find("source") or {}).get("src", "")
                out.append(mk(VIDEO, f, v.sourceline, lines, "majeure",
                              f"Vidéo en lecture automatique{f' ({src.rsplit(chr(47), 1)[-1]})' if src else ''} : "
                              "téléchargée à chaque visite, même si personne ne la regarde",
                              'Retirer autoplay, ajouter preload="none" et une image poster ; proposer une version légère'))
    return out


WEIGHT = Check(id="green.image_weight", axis="green", kind="static", applies_to=["*"], run=run_weight,
               params={"max_kb": 500, "warn_kb": 200}, refs=["RGESN"])
FORMAT = Check(id="green.image_format", axis="green", kind="static", applies_to=["*"], run=run_format,
               params={"min_kb": 50}, refs=["RGESN"])
VIDEO = Check(id="green.video_autoplay", axis="green", kind="static", applies_to=HTML_FILES, run=run_video,
              refs=["RGESN"])
CHECKS = [WEIGHT, FORMAT, VIDEO]
