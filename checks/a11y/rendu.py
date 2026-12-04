"""Rendu visuel (RGAA 1.8, 3.1, 3.2, 10.3, 10.11 ; WCAG 1.4.10, 2.5.8) : Claude regarde les pages comme un humain.

Chrome (ou Edge) headless capture chaque page en bureau (1280 px) et en mobile (390 px) ; Claude ouvre les
captures et signale ce qu'un utilisateur voit et que l'analyse du code ne voit pas.
Sécurité (AGENTS.md, règle 5) : on rend une copie dans un dossier temporaire, scripts retirés et bloqués
par CSP : aucun code du dépôt audité ne s'exécute, rien n'y est écrit.
Templates EJS : partials inclus, balises <% %> retirées, valeurs dynamiques remplacées par « Exemple ».
"""
import hashlib
import os
import posixpath
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from core.contracts import Check

from checks.a11y._common import ask_findings, lines_of

PROMPT = Path(__file__).resolve().parents[2] / "prompts" / "a11y_rendu.md"
BROWSERS = ["chrome", "google-chrome", "chromium", "chromium-browser", "msedge",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
PAGE = re.compile(r"<(?:html|body|main)\b|include\(", re.I)
SCRIPT = re.compile(r"<script\b[\s\S]*?</script\s*>", re.I)
INCLUDE = re.compile(r"""<%[-=]\s*include\(\s*["']([^"']+)["'][^%]*%>""")
EJS_OUT = re.compile(r"<%[=-][\s\S]*?%>")
EJS_ANY = re.compile(r"<%[\s\S]*?%>")
ROOT_URL = re.compile(r"""(\b(?:href|src)\s*=\s*["'])/(?!/)([^"'?#]*)""", re.I)
HEAD = re.compile(r"<head\b[^>]*>", re.I)
# sous le dossier temporaire du système : c'est le dossier courant de claude -p, qui peut donc lire les captures
SHOTS = Path(tempfile.gettempdir()) / "audit-rendu"
# Chrome headless n'ouvre pas de fenêtre de moins de ~500 px : la largeur mobile est donnée par une iframe
MOBILE = ('<!DOCTYPE html><html><body style="margin:0;background:#bbb"><iframe src="{src}" style="display:block;'
          'width:{w}px;height:{h}px;border:0;background:#fff"></iframe></body></html>')


def _browser() -> str | None:
    for b in BROWSERS:
        found = shutil.which(b) or (b if Path(b).is_file() else None)
        if found:
            return found
    return None


def _flatten(ctx, rel: str, paths: set, depth: int = 0) -> str:
    text = ctx.read(rel)
    if not rel.endswith(".ejs"):
        return text

    def include(m):
        p = posixpath.normpath(posixpath.join(posixpath.dirname(rel), m[1]))
        p = p if p.endswith(".ejs") else p + ".ejs"
        return _flatten(ctx, p, paths, depth + 1) if depth < 3 and p in paths else ""
    return EJS_ANY.sub("", EJS_OUT.sub("Exemple", INCLUDE.sub(include, text)))


def _page(ctx, rel: str, paths: set) -> str:
    repo = Path(ctx.repo)
    html = SCRIPT.sub("", _flatten(ctx, rel, paths))

    def root_url(m):  # URL absolue servie par le serveur : on cherche le fichier dans le dépôt
        for base in ("", "public/", "static/", "assets/"):
            if base + m[2] in paths:
                return m[1] + (repo / (base + m[2])).as_uri()
        return m[0]
    html = ROOT_URL.sub(root_url, html)
    head = ("<meta http-equiv=\"Content-Security-Policy\" content=\"script-src 'none'\">"
            f'<base href="{(repo / rel).parent.as_uri()}/">')
    m = HEAD.search(html)
    return html[:m.end()] + head + html[m.end():] if m else head + html


def _shot(browser: str, page: Path, png: Path, width: int, height: int) -> bool:
    # --blink-settings=scriptEnabled=false casse --screenshot : les scripts sont coupés dans la copie (CSP)
    subprocess.run([browser, "--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                    f"--user-data-dir={png.with_suffix('')}-profil", f"--window-size={width},{height}",
                    f"--screenshot={png}", page.as_uri()], capture_output=True, timeout=60, check=False)
    return png.is_file()


def _stamp(ctx, html: str) -> str:
    """Empreinte de ce que Chrome affiche : la page et tout le CSS du dépôt. Pas les pixels : polices et CDN
    chargés par le réseau font varier la capture d'un run à l'autre."""
    h = hashlib.sha256(html.encode("utf-8"))
    for f in sorted(f["path"] for f in ctx.inventory["files"] if f["path"].endswith(".css")):
        h.update(ctx.read(f).encode("utf-8"))
    return h.hexdigest()[:16]


def _keep(png: Path, name: str, kept: list) -> Path:
    """Capture renommée d'après l'empreinte de la page : même page, même prompt, la réponse est relue de la mémoire."""
    dest = SHOTS / name
    os.replace(png, dest)
    kept.append(dest)
    return dest


def run(files, ctx):
    if ctx.mode in ("local", "static"):
        return []
    browser = _browser()
    if not browser:
        ctx.emit(ctx.run_id, "rendu", CHECK.id, "skipped", reason="ni Chrome ni Edge trouvé")
        return []
    paths = {f["path"] for f in ctx.inventory["files"]}
    pages = [f for f in files if "partials/" not in f and "layout" not in f
             and PAGE.search(ctx.read(f))][:CHECK.params["max_pages"]]
    template = PROMPT.read_text(encoding="utf-8")
    SHOTS.mkdir(exist_ok=True)
    tmp, kept = Path(tempfile.mkdtemp(prefix="audit-rendu-")), []

    def one(item):
        i, rel = item
        page = tmp / f"page{i}.html"
        html = _page(ctx, rel, paths)
        page.write_text(html, encoding="utf-8")
        stamp = _stamp(ctx, html)
        (bw, bh), (mw, mh) = CHECK.params["bureau"], CHECK.params["mobile"]
        frame = tmp / f"page{i}-cadre.html"
        frame.write_text(MOBILE.format(src=page.as_uri(), w=mw, h=mh), encoding="utf-8")
        shots = []
        if _shot(browser, page, tmp / f"page{i}-bureau.png", bw, bh):
            shots.append(f"- bureau ({bw} px de large) : {_keep(tmp / f'page{i}-bureau.png', f'{stamp}-bureau.png', kept)}")
        if _shot(browser, frame, tmp / f"page{i}-mobile.png", max(mw, 500), mh):
            shots.append(f"- mobile ({mw} px de large, à gauche ; la bande grise à droite est hors de l'écran) : "
                         f"{_keep(tmp / f'page{i}-mobile.png', f'{stamp}-mobile.png', kept)}")
        if not shots:
            ctx.emit(ctx.run_id, "rendu", CHECK.id, "error", file=rel, reason="capture impossible")
            return []
        numbered = "\n".join(f"{n}: {line}" for n, line in enumerate(lines_of(ctx, rel), 1))
        prompt = (template.replace("{shots}", "\n".join(shots)).replace("{file}", rel)
                  .replace("{content}", numbered))
        return ask_findings(CHECK, ctx, rel, prompt)

    try:
        with ThreadPoolExecutor(4) as pool:
            return [f for out in pool.map(one, enumerate(pages)) for f in out]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        for png in kept:
            png.unlink(missing_ok=True)


CHECK = Check(
    id="a11y.rendu", axis="a11y", kind="llm_cloud",
    applies_to=["*.html", "*.htm", "*.ejs"], run=run, prompt="a11y_rendu.md",
    params={"max_pages": 6, "bureau": [1280, 2000], "mobile": [390, 1800]},
    refs=["RGAA 3.2", "RGAA 3.1", "RGAA 10.11", "WCAG 1.4.10", "WCAG 2.5.8"],
)
