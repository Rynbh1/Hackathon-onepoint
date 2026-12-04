"""Images et iframes sans loading="lazy" ni dimensions (RGESN 5.3)."""
from core.contracts import Check

from checks.a11y._common import HTML_FILES, mk, parse_html


ABOVE = ("hero", "banner", "bandeau", "entete", "header", "logo")


def _above_fold(t) -> bool:
    """Image d'en-tête ou de bandeau : visible au chargement, le lazy-loading la ralentirait."""
    for p in [t] + list(t.parents):
        if p.name == "header" or any(a in " ".join(p.get("class") or []).lower() for a in ABOVE):
            return True
    return False


def _small(t, f, sizes, min_kb) -> bool:
    src = (t.get("src") or "").split("?")[0].lstrip("/")
    base = f.rsplit("/", 1)[0] if "/" in f else ""
    for cand in (src, f"{base}/{src}".lstrip("/"), f"public/{src}"):
        if cand in sizes:
            return sizes[cand] < min_kb * 1024
    return False


def run(files, ctx):
    sizes = {fi["path"]: fi["size"] for fi in ctx.inventory["files"]}
    out = []
    for f in files:
        soup, lines = parse_html(ctx, f)
        imgs = [t for t in soup.find_all(["img", "iframe"]) if not (t.get("src") or "").startswith("data:")]
        # la première image est souvent au-dessus de la ligne de flottaison : on ne la signale pas
        for t in imgs[1:]:
            if t.get("loading", "").lower() == "lazy" or _above_fold(t) or _small(t, f, sizes, CHECK.params["min_kb"]):
                continue
            out.append(mk(CHECK, f, t.sourceline, lines, "mineure",
                          f"{'Image' if t.name == 'img' else 'Iframe'} téléchargée dès l'ouverture de la page, même hors écran",
                          f'Ajouter loading="lazy" (et width/height pour éviter les sauts de mise en page)',
                          confidence=0.85))
    return out


CHECK = Check(id="green.lazy_loading", axis="green", kind="static", applies_to=HTML_FILES, run=run,
              params={"min_kb": 20}, refs=["RGESN"])
