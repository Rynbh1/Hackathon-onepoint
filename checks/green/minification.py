"""CSS / JS livrés non minifiés, y compris les bibliothèques tirées d'un CDN (RGESN 6.2)."""
import re

from core.contracts import Check

from checks.a11y._common import HTML_FILES, mk, parse_html

KNOWN_MINIFIED = {"leaflet.js"}  # build par défaut déjà minifié (la source est leaflet-src.js)
CDN_LIB = re.compile(r"\.(js|css)(\?|$)")


def _is_minified(text: str) -> bool:
    lines = [l for l in text.split("\n") if l.strip()]
    return bool(lines) and (len(text) / len(lines) > 200)


def run(files, ctx):
    min_kb = CHECK.params["min_kb"]
    sizes = {fi["path"]: fi["size"] for fi in ctx.inventory["files"]}
    out, seen = [], set()
    for f in files:
        soup, lines = parse_html(ctx, f)
        base = f.rsplit("/", 1)[0] if "/" in f else ""
        refs = [(t, t.get("src")) for t in soup.find_all("script", src=True)]
        refs += [(t, t.get("href")) for t in soup.find_all("link", href=True) if "stylesheet" in (t.get("rel") or [])]
        for t, url in refs:
            if not url or ".min." in url or "fonts.googleapis" in url:
                continue
            name = url.split("?")[0].rsplit("/", 1)[-1]
            if name in KNOWN_MINIFIED:
                continue
            if url.startswith(("http://", "https://", "//")):
                if CDN_LIB.search(url.split("?")[0]) and re.search(r"\d+\.\d+", url) and url not in seen:
                    seen.add(url)
                    out.append(mk(CHECK, f, t.sourceline, lines, "mineure",
                                  f"Version non minifiée de « {name} » chargée depuis un CDN (2 à 3 fois plus lourde)",
                                  f"Utiliser {name.rsplit('.', 1)[0]}.min.{name.rsplit('.', 1)[-1]} (ou retirer la dépendance)"))
                continue
            rel = url.lstrip("/")
            cands = [rel, f"{base}/{rel}".lstrip("/"), f"public/{rel}"]
            path = next((c for c in cands if c in sizes), None)
            if not path or path in seen or sizes[path] < min_kb * 1024:
                continue
            if not _is_minified(ctx.read(path)):
                seen.add(path)
                out.append(mk(CHECK, f, t.sourceline, lines, "mineure",
                              f"« {path} » ({sizes[path] / 1024:.0f} Ko) servi tel quel, non minifié",
                              "Minifier en build (esbuild, Vite, cssnano) et servir le fichier .min", confidence=0.8))
    return out


CHECK = Check(id="green.minification", axis="green", kind="static", applies_to=HTML_FILES, run=run,
              params={"min_kb": 5}, refs=["RGESN"])
