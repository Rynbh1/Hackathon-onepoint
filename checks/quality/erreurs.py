"""Gestion des erreurs : erreurs de callback ignorées, async sans try, promesses sans catch,
gestionnaire d'erreurs Express absent."""
from __future__ import annotations

import re

from core.contracts import Check, Finding
from checks.quality._common import JS_FILES, code_only, evidence, line_no, match_close, src_files

_FRONT = re.compile(r"(^|/)(public|static|assets|www|client|front(end)?)/", re.I)


def _f(check, rel, n, text, sev, problem, fix, conf, refs):
    return Finding(axis="qualite", check_id=check, severity=sev, file=rel, line=n,
                   evidence=evidence(text, n), problem=problem, fix=fix, refs=refs, confidence=conf)


# ---------------------------------------------------------------- erreur de callback ignorée

ERR_CB = re.compile(
    r"\bfunction\s*[\w$]*\s*\(\s*(?P<err>err\w*|error|erreur)\s*(?:,[^()]*)?\)\s*\{"
    r"|(?<![\w$.])\(\s*(?P<err2>err\w*|error|erreur)\s*(?:,[^()]*)?\)\s*=>\s*\{")
DB_CALL = re.compile(r"\b(?:db|database|pool|conn\w*|client|connection|sql\w*)\.(?:run|get|all|each|exec|query|execute)\s*\(")
EMPTY_CB = re.compile(r"(?:function\s*[\w$]*\s*\(\s*\)|\(\s*\)\s*=>)\s*\{?\s*$")


def run_err_ignored(files, ctx):
    out = []
    for rel in src_files(files):
        text = ctx.read(rel)
        code = code_only(text)
        for m in ERR_CB.finditer(code):
            err = m["err"] or m["err2"]
            body_start = m.end() - 1
            body_end = match_close(code, body_start)
            if body_end < 0:
                continue
            if re.search(r"(?<![\w$])" + re.escape(err) + r"(?![\w$])", code[body_start:body_end]):
                continue
            n = line_no(text, m.start())
            out.append(_f("quality.erreur_ignoree", rel, n, text, "majeure",
                          f"Le paramètre d'erreur `{err}` du callback n'est jamais testé : un échec (base, réseau, fichier) "
                          "passe inaperçu et le code continue avec des données absentes",
                          f"Commencer le callback par `if ({err}) return next({err});` (ou journaliser et répondre 500)",
                          0.9, ["CWE-252", "CWE-391"]))
        calls = []
        for m in DB_CALL.finditer(code):
            close = match_close(code, m.end() - 1)
            if close > 0:
                calls.append((m, close, code[m.end():close]))
        # API à callbacks (sqlite3, mysql) prouvée par un autre appel du fichier + fichier de routes
        callback_api = any(re.search(r"\bfunction\b|=>", a) for _, _, a in calls)
        routes = re.search(r"\b(?:router|app)\.(?:get|post|put|patch|delete|all|use)\s*\(", code)
        for m, close, args in calls:
            open_ = m.end() - 1
            if callback_api and routes and not re.search(r"\bfunction\b|=>", args) \
                    and not re.search(r"\b(?:await|return)\s*$|=\s*$|\.then\s*\(", code[:m.start()][-40:] + code[close:close + 12]):
                n = line_no(text, m.start())
                out.append(_f("quality.erreur_ignoree", rel, n, text, "majeure",
                              "Requête SQL lancée sans callback : en cas d'échec l'erreur est perdue et la route répond "
                              "comme si l'opération avait réussi",
                              "Passer un callback `function (err) { if (err) return next(err); res.send(...); }` et ne "
                              "répondre qu'une fois l'écriture terminée",
                              0.8, ["CWE-252", "CWE-391"]))
                continue
            # dernier argument = callback sans paramètre ?
            last = re.search(r"(?:function\s*[\w$]*\s*\(\s*\)|\(\s*\)\s*=>)\s*\{", args)
            if not last:
                continue
            # ce callback doit être le dernier argument (son bloc se ferme juste avant `)`)
            bstart = open_ + 1 + last.end() - 1
            bend = match_close(code, bstart)
            if bend < 0 or code[bend + 1:close].strip():
                continue
            n = line_no(text, open_ + 1 + last.start())
            out.append(_f("quality.erreur_ignoree", rel, n, text, "majeure",
                          "Callback de requête SQL sans paramètre d'erreur : un échec de l'écriture est ignoré et l'utilisateur "
                          "reçoit une réponse de succès",
                          "Déclarer `function (err) { if (err) return next(err); ... }` et passer `next` au gestionnaire de route",
                          0.9, ["CWE-252", "CWE-391"]))
    return out


# ---------------------------------------------------------------- async sans try/catch

ASYNC_CB = re.compile(r"\basync\s+(?:function\s*[\w$]*\s*\([^()]*\)|\([^()]*\)\s*=>|[\w$]+\s*=>)\s*\{")


def run_async_no_try(files, ctx):
    out = []
    for rel in src_files(files):
        if _FRONT.search(rel):
            continue
        text = ctx.read(rel)
        code = code_only(text)
        for m in ASYNC_CB.finditer(code):
            before = code[:m.start()].rstrip()
            if not before or before[-1] not in "(,":
                continue  # seulement les fonctions passées en argument (route, callback)
            bstart = m.end() - 1
            bend = match_close(code, bstart)
            if bend < 0:
                continue
            body = code[bstart:bend]
            if not re.search(r"\bawait\b", body) or re.search(r"\btry\s*\{|\.catch\s*\(", body):
                continue
            n = line_no(text, m.start())
            out.append(_f("quality.async_sans_try", rel, n, text, "majeure",
                          "Callback async avec `await` sans try/catch : Express 4 ne capture pas les promesses rejetées, "
                          "la requête reste bloquée et Node arrête le processus sur rejet non géré",
                          "Entourer le corps de `try { ... } catch (err) { next(err); }` (ou passer à Express 5)",
                          0.9, ["CWE-248", "CWE-755"]))
    return out


# ---------------------------------------------------------------- .then() sans .catch()

THEN = re.compile(r"\.then\s*\(")


def run_then_no_catch(files, ctx):
    out = []
    for rel in src_files(files):
        text = ctx.read(rel)
        code = code_only(text)
        done_until = -1
        for m in THEN.finditer(code):
            if m.start() < done_until:
                continue
            # fin de la chaîne .then().then().catch()
            pos, has_catch = m.start(), False
            while True:
                mm = re.compile(r"\s*\.(then|catch|finally)\s*\(").match(code, pos)
                if not mm:
                    break
                has_catch |= mm[1] == "catch" or (mm[1] == "then" and _then_has_two_args(code, mm.end() - 1))
                close = match_close(code, mm.end() - 1)
                if close < 0:
                    break
                pos = close + 1
            done_until = pos
            # début de l'instruction
            k = max(code.rfind(";", 0, m.start()), code.rfind("{", 0, m.start()), code.rfind("}", 0, m.start()))
            stmt = code[k + 1:m.start()]
            if has_catch or re.search(r"\b(return|await|yield)\b|[^=!<>]=[^=>]|=>\s*$", stmt):
                continue  # promesse renvoyée ou stockée : l'appelant la gère
            start = k + 1 + (len(stmt) - len(stmt.lstrip()))
            n = line_no(text, start)
            out.append(_f("quality.promesse_sans_catch", rel, n, text, "mineure",
                          "Chaîne `.then()` sans `.catch()` : une erreur réseau ou un JSON invalide devient un rejet non géré "
                          "et l'utilisateur ne reçoit aucun retour",
                          "Ajouter `.catch(function (err) { /* message à l'utilisateur */ })` en fin de chaîne "
                          "et vérifier `r.ok` avant `r.json()`",
                          0.85, ["CWE-755"]))
    return out


def _then_has_two_args(code, open_):
    close = match_close(code, open_)
    args, depth = code[open_ + 1:close], 0
    for ch in args:
        if ch in "({[":
            depth += 1
        elif ch in ")}]":
            depth -= 1
        elif ch == "," and depth == 0:
            return True
    return False


# ---------------------------------------------------------------- gestionnaire d'erreurs Express

APP = re.compile(r"(?:const|let|var)\s+[\w$]+\s*=\s*express\s*\(\s*\)")
ERR_MW = re.compile(r"\(\s*(?:err\w*|error|erreur|e)\s*,\s*[\w$]+\s*,\s*[\w$]+\s*,\s*[\w$]+\s*\)")
NEXT_ERR = re.compile(r"\bnext\s*\(\s*(?:err\w*|error|erreur|e)\s*\)")


def run_error_handler(files, ctx):
    files = src_files(files)
    codes = {rel: code_only(ctx.read(rel)) for rel in files}
    if not any(NEXT_ERR.search(c) for c in codes.values()):
        return []  # aucune erreur transmise à Express : rien à gérer
    if any(ERR_MW.search(c) for c in codes.values()):
        return []
    out = []
    for rel, code in codes.items():
        for m in APP.finditer(code):
            text = ctx.read(rel)
            n = line_no(text, m.start())
            out.append(_f("quality.gestionnaire_erreurs_absent", rel, n, text, "majeure",
                          "Les routes appellent `next(err)` mais aucun middleware d'erreur n'est déclaré : Express renvoie "
                          "sa page par défaut avec la pile d'appels (hors NODE_ENV=production) et rien n'est journalisé",
                          "Ajouter après les routes `app.use(function (err, req, res, next) { console.error(err); "
                          "res.status(500).render('erreur'); });`",
                          0.85, ["CWE-209", "CWE-755"]))
    return out


CHECKS = [
    Check(id="quality.erreur_ignoree", axis="qualite", kind="static", applies_to=JS_FILES, run=run_err_ignored,
          refs=["CWE-252"]),
    Check(id="quality.async_sans_try", axis="qualite", kind="static", applies_to=JS_FILES, run=run_async_no_try,
          refs=["CWE-755"]),
    Check(id="quality.promesse_sans_catch", axis="qualite", kind="static", applies_to=JS_FILES, run=run_then_no_catch,
          refs=["CWE-755"]),
    Check(id="quality.gestionnaire_erreurs_absent", axis="qualite", kind="static", applies_to=JS_FILES,
          run=run_error_handler, refs=["CWE-209"]),
]
