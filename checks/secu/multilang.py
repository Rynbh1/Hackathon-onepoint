"""Injections et configuration dangereuse en Python et PHP (CWE-78/95/89/79/489, OWASP A03/A05)."""
from __future__ import annotations

import re

from core.contracts import Check, Finding
from checks.secu._common import PHP_FILES, PY_FILES, USER_INPUT, is_test, scan, user_input


def _src(files):
    return [f for f in files if not is_test(f)]


def _f(cid, sev, rel, n, text, problem, fix, refs, conf):
    return Finding(axis="securite", check_id=cid, severity=sev, file=rel, line=n, evidence=text,
                   problem=problem, fix=fix, refs=refs, confidence=conf)


# --- commande -------------------------------------------------------------
PY_CMD = re.compile(r"\b(?:os\.(?:system|popen)|subprocess\.(?:run|call|check_call|check_output|Popen)|commands\.getoutput)\s*\((?P<a>[^\n]*)")
PHP_CMD = re.compile(r"(?<![\w>:])(?:system|exec|shell_exec|passthru|popen|proc_open)\s*\((?P<a>[^;\n]*)|`[^`\n]*\$[^`\n]*`")


def run_cmd(files, ctx):
    out = []
    for rel, n, text, m, full in scan(ctx, _src(files), PY_CMD):
        a = m["a"]
        shell = "shell=True" in a.replace(" ", "") or m.group().startswith(("os.", "commands."))
        dyn = re.search(r"\bf[\"']|\+|%|\.format\(|\{", a) or USER_INPUT.search(a)
        if shell and dyn:
            conf = 1.0 if USER_INPUT.search(a) else 0.75
            out.append(_f("secu.injection_commande_py_php", "critique", rel, n, text,
                          "Commande shell construite avec une valeur dynamique : injection de commande possible",
                          "Passer une liste d'arguments sans shell : `subprocess.run(['zip', nom], check=True)`, et valider la valeur sur une liste blanche",
                          ["CWE-78", "OWASP A03"], conf))
    for rel, n, text, m, full in scan(ctx, _src(files), PHP_CMD):
        a = m["a"] or m.group()
        if "$" in a:
            conf = 1.0 if USER_INPUT.search(a) else 0.75
            out.append(_f("secu.injection_commande_py_php", "critique", rel, n, text,
                          "Commande shell construite avec une variable PHP : injection de commande possible",
                          "Éviter le shell ; sinon échapper chaque argument avec escapeshellarg() et valider sur une liste blanche",
                          ["CWE-78", "OWASP A03"], conf))
    return out


# --- eval / exec ----------------------------------------------------------
PY_EVAL = re.compile(r"(?<![\w.])(?:eval|exec)\s*\((?P<a>[^\n]*)")
PHP_EVAL = re.compile(r"(?<![\w>:])(?:eval|assert|create_function)\s*\((?P<a>[^;\n]*)|preg_replace\s*\(\s*['\"][^'\"]*/e['\"]")


def run_eval(files, ctx):
    out = []
    for rx, ext in ((PY_EVAL, ".py"), (PHP_EVAL, ".php")):
        for rel, n, text, m, full in scan(ctx, [f for f in _src(files) if f.endswith(ext)], rx):
            a = (m.groupdict().get("a") or "").strip()
            if rx is PY_EVAL and (not a or re.match(r"[\"'][^\"']*[\"']\s*\)", a)):
                continue  # eval("1+1") littéral
            conf = 1.0 if USER_INPUT.search(a) else 0.75
            out.append(_f("secu.eval_py_php", "critique", rel, n, text,
                          "Exécution dynamique de code (eval/exec) : exécution de code arbitraire si l'entrée est contrôlable",
                          "Supprimer eval/exec : utiliser ast.literal_eval / json.loads (Python) ou une table de fonctions autorisées",
                          ["CWE-95", "OWASP A03"], conf))
    return out


# --- SQL formaté ----------------------------------------------------------
PY_SQL = re.compile(
    r"""\.(?:execute|executemany|executescript|raw|extra)\s*\(\s*(?P<a>f["'][^\n]*\{[^\n]*|["'][^\n]*["']\s*(?:%|\.format\()[^\n]*)""")
PHP_SQL = re.compile(r"""(?:mysqli_query|->query|->exec|mysql_query|pg_query)\s*\((?P<a>[^;\n]*\$[^;\n]*)""")
SQL_WORD = re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE|WHERE)\b", re.I)


def run_sql(files, ctx):
    out = []
    for rx in (PY_SQL, PHP_SQL):
        for rel, n, text, m, full in scan(ctx, _src(files), rx):
            a = m["a"]
            if rx is PHP_SQL and not SQL_WORD.search(a) and not re.search(r"\$\w+\s*\)", a):
                continue
            exprs = [next(g for g in v.groups() if g) for v in re.finditer(r"\{([^}]+)\}|\$(\w+)|%\s*\(?\s*([\w.\[\]'\"]+)", a)]
            if rx is PHP_SQL:
                exprs = ["$" + e if not e.startswith("$") else e for e in exprs]
            conf = max([user_input(e, full) or 0.5 for e in exprs] + [1.0 if USER_INPUT.search(a) else 0.5])
            out.append(_f("secu.injection_sql_py_php", "critique" if conf >= 0.9 else "majeure", rel, n, text,
                          "Requête SQL formatée avec une variable (f-string, %, .format ou interpolation PHP) : injection SQL possible",
                          "Requête paramétrée : `cur.execute('... WHERE id = %s', (id,))` en Python, `$pdo->prepare('... = ?')->execute([$id])` en PHP",
                          ["CWE-89", "OWASP A03"], conf))
    return out


# --- XSS dans les gabarits -----------------------------------------------
TPL_RAW = re.compile(r"\{\{[^}\n]*\|\s*safe\b[^}\n]*\}\}|\{%\s*autoescape\s+(?:false|off)\s*%\}|\{!!.*?!!\}|\bMarkup\s*\(\s*f?[\"'][^\n]*\{|mark_safe\s*\((?P<a>[^)\n]+)\)")
PHP_ECHO = re.compile(r"(?:echo|print)\s+[^;\n]*\$_(?:GET|POST|REQUEST|COOKIE)\b|<\?=\s*\$_(?:GET|POST|REQUEST|COOKIE)\b")


def run_tpl(files, ctx):
    out = []
    for rel, n, text, m, _ in scan(ctx, _src(files), TPL_RAW):
        out.append(_f("secu.xss_gabarit", "critique", rel, n, text,
                      "Échappement HTML désactivé dans le gabarit (|safe, autoescape off, {!! !!}, mark_safe) : XSS si la valeur vient d'un utilisateur",
                      "Laisser l'échappement automatique ({{ valeur }}) ; si du HTML est voulu, le nettoyer avant (bleach, HTMLPurifier)",
                      ["CWE-79", "OWASP A03"], 0.8))
    for rel, n, text, m, _ in scan(ctx, _src([f for f in files if f.endswith(".php")]), PHP_ECHO):
        out.append(_f("secu.xss_gabarit", "critique", rel, n, text,
                      "Paramètre de requête affiché sans échappement : XSS réfléchie",
                      "Afficher `htmlspecialchars($valeur, ENT_QUOTES, 'UTF-8')`",
                      ["CWE-79", "OWASP A03"], 0.95))
    return out


# --- mode debug -----------------------------------------------------------
DEBUG = re.compile(r"^\s*DEBUG\s*=\s*True\b|\.run\([^)\n]*debug\s*=\s*True|ini_set\(\s*['\"]display_errors['\"]\s*,\s*['\"]?(?:1|On|true)", re.M | re.I)


def run_debug(files, ctx):
    return [_f("secu.mode_debug", "majeure", rel, n, text,
               "Mode debug activé dans le code : traces, variables et parfois console interactive exposées aux visiteurs",
               "Lire le mode depuis l'environnement (`DEBUG = os.getenv('DEBUG') == '1'`) et le laisser désactivé en production",
               ["CWE-489", "OWASP A05"], 0.85)
            for rel, n, text, _, _ in scan(ctx, _src(files), DEBUG)]


CHECKS = [
    Check(id="secu.injection_commande_py_php", axis="securite", kind="static", applies_to=PY_FILES + PHP_FILES, run=run_cmd, params={"priorite": 1}, refs=["CWE-78"]),
    Check(id="secu.eval_py_php", axis="securite", kind="static", applies_to=PY_FILES + PHP_FILES, run=run_eval, params={"priorite": 1}, refs=["CWE-95"]),
    Check(id="secu.injection_sql_py_php", axis="securite", kind="static", applies_to=PY_FILES + PHP_FILES, run=run_sql, params={"priorite": 1}, refs=["CWE-89"]),
    Check(id="secu.xss_gabarit", axis="securite", kind="static", applies_to=["*.html", "*.htm", "*.jinja", "*.j2", "*.twig", "*.blade.php", "*.php", "*.py"], run=run_tpl, params={"priorite": 1}, refs=["CWE-79"]),
    Check(id="secu.mode_debug", axis="securite", kind="static", applies_to=PY_FILES + PHP_FILES, run=run_debug, params={"priorite": 2}, refs=["CWE-489"]),
]
