"""Outils partagés des checks sécu (préfixe _ : ignoré par le registre)."""
from __future__ import annotations

import re

JS_FILES = ["*.js", "*.mjs", "*.cjs", "*.ts", "*.jsx", "*.tsx"]
TEMPLATE_FILES = ["*.ejs", "*.html", "*.htm"]

_TEST = re.compile(r"(^|/)(tests?|__tests__|spec|fixtures?)/|\.(test|spec)\.[cm]?[jt]sx?$", re.I)


def is_test(path: str) -> bool:
    """Fichier de test ou de fixture : les faux secrets y sont normaux."""
    return bool(_TEST.search(path))


def lines_of(ctx, rel: str) -> list[str]:
    return ctx.read(rel).split("\n")


def scan(ctx, files, rx: re.Pattern):
    """Comme ctx.grep mais renvoie aussi l'objet match et le texte complet du fichier."""
    for rel in files:
        text = ctx.read(rel)
        lines = text.split("\n")
        for m in rx.finditer(text):
            n = text.count("\n", 0, m.start()) + 1
            yield rel, n, lines[n - 1].strip(), m, text


def tainted(expr: str, text: str) -> float | None:
    """Confiance que `expr` vient de la requête HTTP.

    1.0 : req.* / request.* direct ; 0.95 : variable affectée depuis req.* ;
    None : variable issue d'une table blanche (TRI[req.query.tri]) -> pas de constat ;
    0.5 : origine inconnue.
    """
    expr = expr.strip()
    if re.match(r"(req|request|ctx\.request)\.", expr):
        return 1.0
    name = re.match(r"[A-Za-z_$][\w$]*", expr)
    if not name:
        return 0.5
    m = re.search(r"(?:const|let|var)\s+" + re.escape(name.group()) + r"\s*=\s*([^;\n]+)", text)
    if not m:
        # paramètre destructuré : const { ville } = req.query
        if re.search(r"(?:const|let|var)\s*\{[^}]*\b" + re.escape(name.group()) + r"\b[^}]*\}\s*=\s*req\.", text):
            return 0.95
        return 0.5
    rhs = m.group(1).strip()
    if re.match(r"[A-Za-z_$][\w$]*\s*\[", rhs) and "req." in rhs:
        return None  # liste blanche : TRI[req.query.tri] || "debut"
    if re.match(r"(Number|parseInt|parseFloat)\s*\(", rhs):
        return None  # converti en nombre
    if "req." in rhs or "request." in rhs:
        return 0.95
    return 0.5


PY_FILES = ["*.py"]
PHP_FILES = ["*.php"]

# Entrées utilisateur, tous langages : Express, Flask/Django, PHP, CLI
USER_INPUT = re.compile(
    r"\b(?:req|request)\.(?:query|params|body|cookies|headers|files?)\b"
    r"|\brequest\.(?:args|form|values|json|data|GET|POST|FILES|COOKIES|get_json)\b"
    r"|\$_(?:GET|POST|REQUEST|COOKIE|FILES|SERVER)\b|\bsys\.argv\b|\binput\s*\(")


def user_input(expr: str, text: str) -> float | None:
    """Comme tainted(), étendu aux entrées Python/PHP. 1.0 direct, 0.95 via variable, 0.5 inconnu."""
    if USER_INPUT.search(expr):
        return 1.0
    name = re.match(r"\$?[A-Za-z_][\w$]*", expr.strip())
    if name:
        n = re.escape(name.group())
        m = re.search(r"(?:^|[\s;(])" + n + r"\s*=(?!=)\s*([^;\n]+)", text, re.M)
        if m and USER_INPUT.search(m.group(1)):
            return 0.95
    return tainted(expr, text)
