"""Robustesse : double réponse HTTP, forEach(async), catch vide, appels synchrones dans une route,
code commenté et `debugger`. Règles inspirées de SonarJS (S125, S1186, S2486), ESLint
(no-debugger, no-empty) et Node.js Best Practices (2.x gestion d'erreurs, 7.x performance)."""
from __future__ import annotations

import re

from core.contracts import Check, Finding
from checks.quality._common import JS_FILES, code_only, evidence, line_no, match_close, src_files


def _f(check, rel, n, text, sev, problem, fix, conf, refs=()):
    return Finding(axis="qualite", check_id=check, severity=sev, file=rel, line=n,
                   evidence=evidence(text, n), problem=problem, fix=fix, refs=list(refs), confidence=conf)


RES_CALL = re.compile(r"\bres\.(?:status\s*\([^()]*\)\s*\.\s*)?(send|json|jsonp|redirect|render|end|sendFile|sendStatus|download)\s*\(")
STOP = re.compile(r"\b(return|throw|next\s*\()")


def _enclosing_block_end(code, pos):
    """Fin du bloc { } qui contient pos."""
    depth = 0
    for k in range(pos - 1, -1, -1):
        c = code[k]
        if c == "}":
            depth += 1
        elif c == "{":
            if depth == 0:
                return match_close(code, k)
            depth -= 1
    return -1


# ---------------------------------------------------------------- double réponse

IF = re.compile(r"\bif\s*\(")


def run_double_response(files, ctx):
    out = []
    for rel in src_files(files):
        text = ctx.read(rel)
        code = code_only(text)
        if not RES_CALL.search(code):
            continue
        for m in IF.finditer(code):
            cond_end = match_close(code, m.end() - 1)
            if cond_end < 0:
                continue
            k = cond_end + 1
            while k < len(code) and code[k].isspace():
                k += 1
            if k >= len(code):
                continue
            if code[k] == "{":
                body_end = match_close(code, k)
                if body_end < 0:
                    continue
                body = code[k + 1:body_end]
                after = body_end + 1
            else:
                semi = code.find(";", k)
                if semi < 0:
                    continue
                body = code[k:semi]
                after = semi + 1
            call = RES_CALL.search(body)
            if not call or STOP.search(body):
                continue
            if re.match(r"\s*else\b", code[after:]):
                continue
            block_end = _enclosing_block_end(code, m.start())
            if block_end < 0:
                continue
            rest = code[after:block_end]
            if not RES_CALL.search(rest):
                continue
            n = line_no(text, (k + 1 if code[k] == "{" else k) + call.start())
            out.append(_f("quality.double_reponse", rel, n, text, "majeure",
                          "Réponse HTTP envoyée dans un `if` sans `return` : l'exécution continue et la route répond une "
                          "seconde fois (erreur « Cannot set headers after they are sent »)",
                          "Écrire `return res." + call[1] + "(...)` pour sortir de la fonction après la réponse",
                          0.85, ["CWE-670"]))
    return out


# ---------------------------------------------------------------- forEach(async)

FOREACH_ASYNC = re.compile(r"\.forEach\s*\(\s*async\b")


def run_foreach_async(files, ctx):
    out = []
    for rel in src_files(files):
        text = ctx.read(rel)
        for m in FOREACH_ASYNC.finditer(code_only(text)):
            n = line_no(text, m.start())
            out.append(_f("quality.foreach_async", rel, n, text, "majeure",
                          "`forEach` n'attend pas les callbacks async : la suite du code (et la réponse) s'exécute avant "
                          "la fin des traitements, et leurs erreurs sont perdues",
                          "Utiliser `for (const x of liste) { await ... }` ou `await Promise.all(liste.map(async (x) => ...))`",
                          0.95, ["CWE-362"]))
    return out


# ---------------------------------------------------------------- catch vide / qui avale l'erreur

CATCH = re.compile(r"\bcatch\s*(?:\([^()]*\))?\s*\{|\.catch\s*\(\s*(?:async\s+)?(?:function\s*[\w$]*\s*\([^()]*\)|\([^()]*\)\s*=>|[\w$]+\s*=>)\s*\{")
LOG_ONLY = re.compile(r"^\s*console\.\w+\s*\([^;]*\)\s*;?\s*$", re.S)


def run_empty_catch(files, ctx):
    out = []
    for rel in src_files(files):
        text = ctx.read(rel)
        code = code_only(text)
        for m in CATCH.finditer(code):
            b = m.end() - 1
            e = match_close(code, b)
            if e < 0:
                continue
            body, raw = code[b + 1:e], text[b + 1:e]
            n = line_no(text, m.start())
            if not body.strip():
                if raw.strip():
                    continue  # un commentaire explique pourquoi l'erreur est ignorée
                out.append(_f("quality.catch_vide", rel, n, text, "majeure",
                              "Bloc `catch` vide : l'erreur est avalée sans trace, le programme continue dans un état "
                              "incohérent et le bug devient introuvable",
                              "Journaliser l'erreur et la traiter (`next(err)`, message à l'utilisateur, valeur par défaut "
                              "explicite) ; si l'ignorer est voulu, l'écrire en commentaire",
                              0.9, ["CWE-390", "CWE-1069"]))
            elif LOG_ONLY.match(body):
                out.append(_f("quality.catch_vide", rel, n, text, "mineure",
                              "Le `catch` se contente d'un `console` : l'erreur n'est ni remontée ni signalée à "
                              "l'utilisateur, l'appelant croit que tout s'est bien passé",
                              "Après la journalisation, relancer (`throw err`), appeler `next(err)` ou renvoyer une "
                              "réponse d'erreur explicite",
                              0.75, ["CWE-390"]))
    return out


# ---------------------------------------------------------------- appels synchrones dans une route

ROUTE = re.compile(r"\b[\w$]+\.(?:get|post|put|patch|delete|all|use)\s*\(")
SYNC = re.compile(r"\b(?:[\w$]+\.)?(readFileSync|writeFileSync|appendFileSync|readdirSync|statSync|copyFileSync|"
                  r"execSync|execFileSync|spawnSync|hashSync|compareSync|genSaltSync|pbkdf2Sync|scryptSync|"
                  r"randomFillSync|unlinkSync|mkdirSync)\s*\(")


def run_sync_in_route(files, ctx):
    out = []
    for rel in src_files(files):
        text = ctx.read(rel)
        code = code_only(text)
        seen = set()
        for r in ROUTE.finditer(code):
            e = match_close(code, r.end() - 1)
            if e < 0:
                continue
            args = code[r.end():e]
            if not re.search(r"\bfunction\b|=>", args):
                continue  # pas un gestionnaire de route (ex. app.get('env'))
            for s in SYNC.finditer(args):
                pos = r.end() + s.start()
                if pos in seen:
                    continue
                seen.add(pos)
                n = line_no(text, pos)
                out.append(_f("quality.sync_dans_route", rel, n, text, "majeure",
                              f"`{s[1]}` dans un gestionnaire de requête : l'appel bloque la boucle d'événements et "
                              "met en attente toutes les autres requêtes du serveur",
                              f"Utiliser la version asynchrone (`await fs.promises.{s[1][:-4]}(...)`, "
                              f"`await bcrypt.{s[1][:-4]}(...)`…) ou faire l'opération une seule fois au démarrage",
                              0.85, ["CWE-1050"]))
    return out


# ---------------------------------------------------------------- code commenté / debugger

DEBUGGER = re.compile(r"(?<![\w$.])debugger\s*;?")
LINE_COMMENT = re.compile(r"^\s*//\s?(.*)$")
CODE_LIKE = re.compile(
    r"^(?:(?:const|let|var|return|if|for|while|function|import|export|await|async)\b.*"
    r"|[\w$.\[\]'\"]+\s*\(.*\)\s*;?"
    r"|[\w$.\[\]]+\s*[+\-*/]?=\s*[^=].*;"
    r"|\}\s*(?:else\b.*)?[;)]*"
    r"|.*[;{]\s*)$")


def run_commented_code(files, ctx):
    out = []
    for rel in src_files(files):
        text = ctx.read(rel)
        code = code_only(text)
        for m in DEBUGGER.finditer(code):
            n = line_no(text, m.start())
            out.append(_f("quality.code_commente", rel, n, text, "mineure",
                          "Instruction `debugger` oubliée : elle met l'exécution en pause dès que les outils de "
                          "développement sont ouverts",
                          "Supprimer la ligne `debugger`", 0.95))
        lines = text.split("\n")
        i = 0
        while i < len(lines):
            mm = LINE_COMMENT.match(lines[i])
            if not mm:
                i += 1
                continue
            start, code_lines = i, 0
            while i < len(lines) and LINE_COMMENT.match(lines[i]):
                body = LINE_COMMENT.match(lines[i])[1].strip()
                if body and CODE_LIKE.match(body) and not re.search(r"https?://|eslint|@ts-|TODO|FIXME", body) \
                        and re.search(r"[;{}()=]", body):
                    code_lines += 1
                i += 1
            if code_lines >= 2:
                n = start + 1
                out.append(_f("quality.code_commente", rel, n, text, "mineure",
                              f"Bloc de {code_lines} lignes de code mis en commentaire : code mort qui gêne la lecture "
                              "et finit par diverger du code réel",
                              "Supprimer le bloc : l'historique Git garde l'ancienne version si besoin", 0.85))
    return out


CHECKS = [
    Check(id="quality.double_reponse", axis="qualite", kind="static", applies_to=JS_FILES, run=run_double_response),
    Check(id="quality.foreach_async", axis="qualite", kind="static", applies_to=JS_FILES, run=run_foreach_async),
    Check(id="quality.catch_vide", axis="qualite", kind="static", applies_to=JS_FILES, run=run_empty_catch),
    Check(id="quality.sync_dans_route", axis="qualite", kind="static", applies_to=JS_FILES, run=run_sync_in_route),
    Check(id="quality.code_commente", axis="qualite", kind="static", applies_to=JS_FILES, run=run_commented_code),
]
