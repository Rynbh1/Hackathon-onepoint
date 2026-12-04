"""Configuration nginx : compression et cache HTTP des fichiers statiques."""
import re

from core.contracts import Check

from checks.a11y._common import mk

SERVER = re.compile(r"\bserver\s*\{")


def _is_nginx(text: str) -> bool:
    return bool(SERVER.search(text)) and ("location" in text or "listen" in text)


def _find(lines, rx):
    for i, l in enumerate(lines, 1):
        if re.search(rx, l) and not l.strip().startswith("#"):
            return i
    return None


def run_gzip(files, ctx):
    out = []
    for f in files:
        text = ctx.read(f)
        if not _is_nginx(text):
            continue
        lines = text.split("\n")
        if _find(lines, r"\b(gzip|brotli)\s+on\b"):
            continue
        n = _find(lines, r"\bgzip\s+off\b")
        out.append(mk(GZIP, f, n, lines, "majeure",
                      "Compression HTTP " + ("désactivée (gzip off)" if n else "absente (ni gzip ni brotli)")
                      + " : HTML, CSS et JS voyagent 3 à 5 fois plus lourds",
                      "gzip on; gzip_types text/css application/javascript application/json image/svg+xml; (ou brotli)",
                      evidence=None if n else f))
    return out


def run_cache(files, ctx):
    out = []
    for f in files:
        text = ctx.read(f)
        if not _is_nginx(text):
            continue
        lines = text.split("\n")
        for i, l in enumerate(lines, 1):
            if re.search(r"Cache-Control\s+\"?[^;]*no-store", l):
                out.append(mk(CACHE, f, i, lines, "majeure",
                              "Cache-Control: no-store sur des fichiers statiques : retéléchargés à chaque page vue",
                              'Remplacer par expires 30d; add_header Cache-Control "public, max-age=2592000, immutable";'))
        if not re.search(r"\bexpires\b|max-age", text):
            out.append(mk(CACHE, f, None, lines, "mineure",
                          "Aucune durée de cache HTTP (ni expires ni max-age) pour les fichiers statiques",
                          'location ~* \\.(css|js|png|jpg|webp|svg|woff2)$ { expires 30d; }', evidence=f))
    return out


GZIP = Check(id="green.nginx_compression", axis="green", kind="static", applies_to=["*.conf", "nginx*", "*.nginx"],
             run=run_gzip, refs=["RGESN"])
CACHE = Check(id="green.nginx_cache", axis="green", kind="static", applies_to=["*.conf", "nginx*", "*.nginx"],
              run=run_cache, refs=["RGESN"])
CHECKS = [GZIP, CACHE]
