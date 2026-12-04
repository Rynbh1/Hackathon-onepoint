"""Code mort / appel cassé : le front appelle une route d'API que le serveur Express ne déclare pas."""
from __future__ import annotations

import re

from core.contracts import Check, Finding
from checks.quality._common import JS_FILES, evidence, line_no, src_files

ROUTE = re.compile(r"""\b[\w$]+\.(get|post|put|patch|delete|all)\s*\(\s*["'`](/[^"'`]*)["'`]""")
ROUTE_CHAIN = re.compile(r"""\.route\s*\(\s*["'`](/[^"'`]*)["'`]\s*\)((?:\s*\.(?:get|post|put|patch|delete|all)\s*\()+)""")
MOUNT = re.compile(r"""\.use\s*\(\s*["'`](/[^"'`]*)["'`]""")
FETCH = re.compile(r"""\bfetch\s*\(\s*["'](/[^"']*)["']\s*(?P<concat>\+)?(?P<rest>[^;]{0,200})""")
EJS_TEMPLATES = ["*.ejs", "*.html", "*.hbs", "*.pug"]


def _to_rx(path: str) -> str:
    out = []
    for seg in path.strip("/").split("/"):
        if not seg:
            continue
        if seg == "*":
            out.append(".*")
        elif seg.startswith(":"):
            out.append("[^/]+")
        else:
            out.append(re.escape(seg))
    return "/" + "/".join(out)


def run(files, ctx):
    files = src_files(files)
    routes, mounts = [], {""}
    for rel in files:
        text = ctx.read(rel)
        for m in ROUTE.finditer(text):
            routes.append((m[1].upper(), m[2]))
        for m in ROUTE_CHAIN.finditer(text):
            routes.append(("ALL", m[1]))
        for m in MOUNT.finditer(text):
            mounts.add(m[1].rstrip("/"))
    if not routes:
        return []  # pas de serveur Express dans le dépôt (API externe) : on ne peut rien affirmer
    patterns = []
    for method, r in routes:
        for mnt in mounts:
            full = (mnt + ("" if r == "/" else r)) or "/"
            patterns.append((method, re.compile(_to_rx(full).rstrip("/") + "/?$")))

    out = []
    for rel in files:
        text = ctx.read(rel)
        for m in FETCH.finditer(text):
            url = m[1].split("?")[0]
            if "." in url.rsplit("/", 1)[-1]:
                continue  # fichier statique (.json, .html)
            meth = re.search(r"""method\s*:\s*["'](\w+)["']""", m["rest"])
            method = meth[1].upper() if meth else "GET"
            # URL concaténée : "/api/x/" + id -> on teste avec un segment fictif
            probe = url + "x1" if m["concat"] and url.endswith("/") else url
            if any((meth_ in ("ALL", method)) and rx.match(probe) for meth_, rx in patterns):
                continue
            if m["concat"] and not url.endswith("/"):
                # "/api/x" + suffixe : il suffit qu'une route commence par ce préfixe
                if any(rx.pattern.startswith(re.escape(url).replace("\\/", "/")) for _, rx in patterns):
                    continue
                continue  # suffixe inconnu : on s'abstient
            n = line_no(text, m.start())
            out.append(Finding(
                axis="qualite", check_id="quality.route_inexistante", severity="majeure",
                file=rel, line=n, evidence=evidence(text, n),
                problem=f"Le front appelle `{method} {url}{'…' if m['concat'] else ''}` mais aucune route Express ne "
                        "correspond : la fonctionnalité ne marche pas (404) et le code est mort",
                fix="Déclarer la route côté serveur (ex. `router.post('" + url.rstrip('/') + "/:id', ...)`) "
                    "ou supprimer l'appel et le bouton qui le déclenche",
                refs=[], confidence=0.8))
    return out


CHECK = Check(id="quality.route_inexistante", axis="qualite", kind="static", applies_to=JS_FILES, run=run)
