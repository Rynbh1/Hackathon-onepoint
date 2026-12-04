"""Polling réseau : setInterval qui relance une requête à intervalle court."""
import re

from core.contracts import Check

from checks.a11y._common import CODE_FILES, line_at, mk

INTERVAL = re.compile(r"setInterval\(\s*(?:(\w+)|(?:async\s*)?(?:function\b|\([^)]*\)\s*=>))", re.S)
NETWORK = re.compile(r"\bfetch\(|axios\.|\$\.(ajax|get|post|getJSON)\(|XMLHttpRequest|\.load\(")
DELAY = re.compile(r",\s*(\d[\d_\s*]*|[\w.]+)\s*\)")
SCROLL = re.compile(r"addEventListener\(\s*['\"](scroll|resize|mousemove|input|keyup)['\"]")
THROTTLE = re.compile(r"throttle|debounce|requestAnimationFrame|IntersectionObserver|passive", re.I)


def _body_after(text: str, start: int, n_lines: int = 25) -> str:
    end = start
    for _ in range(n_lines):
        nxt = text.find("\n", end + 1)
        if nxt == -1:
            return text[start:]
        end = nxt
    return text[start:end]


def _delay(raw: str, ctx) -> int | None:
    """Délai en ms : littéral, ou constante (CONFIG.x / X) retrouvée dans le code du dépôt."""
    if raw[0].isdigit():  # 2000, 60 * 1000, 5_000
        total = 1
        for part in raw.replace("_", "").split("*"):
            total *= int(part.strip() or 1)
        return total
    name = raw.rsplit(".", 1)[-1]
    rx = re.compile(rf"\b{re.escape(name)}\s*[:=]\s*([\d_]+)\b")
    for fi in ctx.inventory["files"]:
        if fi["path"].endswith((".js", ".ts", ".jsx", ".tsx", ".json", ".mjs")) and not fi["binary"]:
            m = rx.search(ctx.read(fi["path"]))
            if m:
                return int(m.group(1).replace("_", ""))
    return None


def run(files, ctx):
    out = []
    for f in files:
        text = ctx.read(f)
        lines = text.split("\n")
        for m in INTERVAL.finditer(text):
            name = m.group(1)
            if name:
                d = re.search(rf"function\s+{name}\s*\(|\b{name}\s*=\s*(async\s*)?(function|\()", text)
                body = _body_after(text, d.start()) if d else ""
            else:
                body = _body_after(text, m.end())
            if not NETWORK.search(body):
                continue
            dm = DELAY.search(text, m.end(), m.end() + 2000)
            delay = _delay(dm.group(1), ctx) if dm else None
            if delay is not None and delay >= POLL.params["max_ms"]:
                continue
            every = f"toutes les {delay / 1000:g} s" if delay else "en boucle"
            out.append(mk(POLL, f, line_at(text, m.start()), lines, "majeure",
                          f"Polling réseau {every}{f' via {name}()' if name else ''} : requêtes continues même quand rien ne change"
                          + (f" (≈ {86400000 // delay:,} requêtes par jour et par onglet ouvert)".replace(",", " ") if delay else ""),
                          "Allonger fortement l'intervalle et le suspendre si l'onglet est caché (visibilitychange), "
                          "ou passer à SSE/WebSocket ; ajouter un cache HTTP côté serveur", confidence=0.9))
    return out


def run_events(files, ctx):
    out = []
    for f in files:
        text = ctx.read(f)
        lines = text.split("\n")
        for m in SCROLL.finditer(text):
            body = _body_after(text, m.start(), 8)
            if THROTTLE.search(body):
                continue
            out.append(mk(EVENTS, f, line_at(text, m.start()), lines, "mineure",
                          f"Gestionnaire « {m.group(1)} » sans limitation : exécuté des dizaines de fois par seconde"
                          + (" et re-parcourt le DOM à chaque fois" if "querySelector" in body else ""),
                          "Utiliser IntersectionObserver (animations au défilement) ou un throttle/requestAnimationFrame",
                          confidence=0.8))
    return out


POLL = Check(id="green.polling", axis="green", kind="static", applies_to=CODE_FILES + ["*.html", "*.ejs"], run=run,
             params={"max_ms": 60000}, refs=["RGESN"])
EVENTS = Check(id="green.unthrottled_events", axis="green", kind="static", applies_to=CODE_FILES, run=run_events,
               refs=["RGESN"])
CHECKS = [POLL, EVENTS]
