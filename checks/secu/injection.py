"""Injections : SQL, commande, eval, XSS (EJS non échappé, DOM, res.send). CWE-89/78/95/79, OWASP A03."""
from __future__ import annotations

import re

from core.contracts import Check, Finding
from checks.secu._common import JS_FILES, TEMPLATE_FILES, is_test, scan, tainted

SQL_KW = re.compile(r"\b(SELECT|INSERT\s+INTO|UPDATE|DELETE\s+FROM|WHERE|ORDER\s+BY|LIKE|VALUES|GROUP\s+BY|LIMIT)\b")
# "... WHERE x = '" + ville      |   `... ${colonne}`
CONCAT = re.compile(r"""["']\s*\+\s*(?P<a>[A-Za-z_$][\w$.\[\]"']*)|(?P<b>[A-Za-z_$][\w$.\[\]]*)\s*\+\s*["']""")
INTERP = re.compile(r"\$\{\s*(?P<e>[^}]+)\}")
TEMPLATE = re.compile(r"`[^`]*`", re.S)


def run_sql(files, ctx):
    out, seen = [], set()
    files = [f for f in files if not is_test(f)]
    # 1) concaténation sur une ligne qui contient un mot-clé SQL
    line_rx = re.compile(r"^.*$", re.M)
    for rel, n, text, m, full in scan(ctx, files, line_rx):
        raw = m.group()
        if not SQL_KW.search(raw) or raw.lstrip().startswith(("//", "*")):
            continue
        for c in CONCAT.finditer(raw):
            expr = c["a"] or c["b"]
            conf = tainted(expr, full)
            if conf is not None and (rel, n) not in seen:
                seen.add((rel, n))
                out.append(_sql(rel, n, text, expr, conf))
                break
    # 2) gabarits `...${x}...` contenant du SQL
    for rel, _, _, m, full in scan(ctx, files, TEMPLATE):
        body = m.group()
        if not SQL_KW.search(body):
            continue
        for i in INTERP.finditer(body):
            conf = tainted(i["e"], full)
            if conf is None:
                continue
            pos = m.start() + i.start()
            n = full.count("\n", 0, pos) + 1
            if (rel, n) in seen:
                continue
            seen.add((rel, n))
            out.append(_sql(rel, n, full.split("\n")[n - 1].strip(), i["e"].strip(), conf))
    return out


def _sql(rel, n, text, expr, conf):
    return Finding(
        axis="securite", check_id="secu.injection_sql", severity="critique" if conf >= 0.9 else "majeure",
        file=rel, line=n, evidence=text,
        problem=f"Requête SQL construite par concaténation de `{expr}`"
                + (" (donnée de la requête HTTP) : injection SQL possible" if conf >= 0.9 else " : injection SQL possible si la valeur est contrôlée par l'utilisateur"),
        fix="Utiliser une requête paramétrée : placeholder `?` dans le SQL et la valeur dans le tableau de paramètres "
            "(pour LIKE : `LIKE ?` avec `'%' + valeur + '%'` en paramètre)",
        refs=["CWE-89", "OWASP A03"], confidence=conf)


EVAL = re.compile(r"(?<![\w$.])(eval|Function)\s*\((?P<arg>[^)]*)|new\s+Function\s*\((?P<arg2>[^)]*)|(?<![\w$.])set(?:Timeout|Interval)\s*\(\s*(?P<arg3>[\"'`])")


def run_eval(files, ctx):
    out = []
    for rel, n, text, m, full in scan(ctx, [f for f in files if not is_test(f)], EVAL):
        arg = (m["arg"] or m["arg2"] or "").strip()
        if m.group(1) == "Function" and not m.group().startswith("new"):
            continue
        user = bool(re.search(r"\b(req|request)\.", arg)) or (arg and tainted(arg, full) == 0.95)
        out.append(Finding(
            axis="securite", check_id="secu.eval", severity="critique",
            file=rel, line=n, evidence=text,
            problem=("eval() exécute du code fourni par l'utilisateur : exécution de code arbitraire sur le serveur"
                     if user else "Exécution dynamique de code (eval / new Function / setTimeout chaîne) : code arbitraire si l'entrée est contrôlable"),
            fix="Supprimer eval : remplacer par JSON.parse, une table de fonctions autorisées ou des filtres explicites (ex. comparer des champs connus)",
            refs=["CWE-95", "OWASP A03"], confidence=1.0 if user else 0.75))
    return out


CHILD = re.compile(r"""require\(\s*["'](node:)?child_process["']\s*\)|from\s+["'](node:)?child_process["']""")
EXEC = re.compile(r"(?<![\w$])(?:\w+\.)?(exec|execSync|spawn|spawnSync|execFile|execFileSync)\s*\((?P<args>[^;]*)")


def run_cmd(files, ctx):
    out = []
    for rel in [f for f in files if not is_test(f)]:
        if not CHILD.search(ctx.read(rel)):
            continue
        for _, n, text, m, full in scan(ctx, [rel], EXEC):
            args = m["args"]
            dyn = "+" in args or "${" in args or re.search(r"\b(req|request)\.", args)
            shell = "shell: true" in args.replace("  ", " ")
            if m.group(1).startswith("exec") and not m.group(1).startswith("execFile") and dyn or shell:
                user = bool(re.search(r"\b(req|request)\.", args))
                out.append(Finding(
                    axis="securite", check_id="secu.injection_commande", severity="critique",
                    file=rel, line=n, evidence=text,
                    problem="Commande shell construite avec une valeur dynamique : injection de commande possible",
                    fix="Utiliser execFile/spawn avec un tableau d'arguments (sans shell) et valider la valeur sur une liste blanche",
                    refs=["CWE-78", "OWASP A03"], confidence=1.0 if user else 0.75))
    return out


EJS_RAW = re.compile(r"<%-(?!\s*include\b)\s*(?P<e>.*?)\s*-?%>", re.S)


def run_ejs(files, ctx):
    return [
        Finding(axis="securite", check_id="secu.xss_ejs", severity="critique",
                file=rel, line=n, evidence=text,
                problem=f"`<%- {m['e']} %>` affiche la valeur sans échappement HTML : XSS stockée/réfléchie si elle vient d'un utilisateur",
                fix=f"Remplacer par `<%= {m['e']} %>` (échappé) ; si du HTML est voulu, le nettoyer avant avec DOMPurify/sanitize-html",
                refs=["CWE-79", "OWASP A03"], confidence=0.9)
        for rel, n, text, m, _ in scan(ctx, files, EJS_RAW)
    ]


DOM_SINK = re.compile(r"\.(innerHTML|outerHTML)\s*\+?=\s*(?P<v>[^;\n]+)|\.insertAdjacentHTML\s*\(\s*[^,]+,\s*(?P<v2>[^)\n]+)|document\.write(?:ln)?\s*\((?P<v3>[^)\n]+)|dangerouslySetInnerHTML\s*=\s*\{\{\s*__html\s*:\s*(?P<v4>[^}\n]+)")
LITERAL = re.compile(r"""^\s*(["'])[^"'\\]*\1\s*;?\s*$|^\s*`[^`$]*`\s*;?\s*$""")
USER_SRC = re.compile(r"location|search|hash|params|query|\.value\b|URLSearchParams|response|data|json|message|commentaire|texte|nom|prenom", re.I)


def run_dom(files, ctx):
    out = []
    for rel, n, text, m, _ in scan(ctx, [f for f in files if not is_test(f)], DOM_SINK):
        v = m["v"] or m["v2"] or m["v3"] or m["v4"] or ""
        if LITERAL.match(v):
            continue  # el.innerHTML = "" : sans risque
        conf = 0.85 if USER_SRC.search(v) else 0.6
        out.append(Finding(
            axis="securite", check_id="secu.xss_dom", severity="critique" if conf >= 0.85 else "majeure",
            file=rel, line=n, evidence=text,
            problem="Insertion de HTML non échappé dans le DOM (innerHTML / document.write) : XSS si la donnée est contrôlable",
            fix="Utiliser textContent ou créer les nœuds avec createElement ; sinon nettoyer avec DOMPurify.sanitize()",
            refs=["CWE-79", "OWASP A03"], confidence=conf))
    return out


SEND = re.compile(r"res\.(send|write|end)\s*\((?P<a>[^;\n]*\b(?:req|request)\.(?:query|params|body)[^;\n]*)\)")


def run_send(files, ctx):
    return [
        Finding(axis="securite", check_id="secu.xss_reflechie", severity="critique",
                file=rel, line=n, evidence=text,
                problem="Donnée de la requête renvoyée telle quelle dans la réponse HTML : XSS réfléchie",
                fix="Renvoyer du JSON (res.json) ou échapper la valeur (rendu via un gabarit avec <%= %>)",
                refs=["CWE-79", "OWASP A03"], confidence=0.8)
        for rel, n, text, m, _ in scan(ctx, [f for f in files if not is_test(f)], SEND)
    ]


CHECKS = [
    Check(id="secu.injection_sql", axis="securite", kind="static", applies_to=JS_FILES + ["*.py", "*.php"], params={"priorite": 1}, run=run_sql, refs=["CWE-89"]),
    Check(id="secu.eval", axis="securite", kind="static", applies_to=JS_FILES, params={"priorite": 1}, run=run_eval, refs=["CWE-95"]),
    Check(id="secu.injection_commande", axis="securite", kind="static", applies_to=JS_FILES, params={"priorite": 1}, run=run_cmd, refs=["CWE-78"]),
    Check(id="secu.xss_ejs", axis="securite", kind="static", applies_to=["*.ejs"], params={"priorite": 1}, run=run_ejs, refs=["CWE-79"]),
    Check(id="secu.xss_dom", axis="securite", kind="static", applies_to=JS_FILES + TEMPLATE_FILES, params={"priorite": 2}, run=run_dom, refs=["CWE-79"]),
    Check(id="secu.xss_reflechie", axis="securite", kind="static", applies_to=JS_FILES, params={"priorite": 2}, run=run_send, refs=["CWE-79"]),
]
