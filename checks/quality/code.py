"""Hygiène du code JS : console.log oubliés, var, ==, TODO/FIXME, require inutilisés, await en boucle."""
from __future__ import annotations

import re

from core.contracts import Check, Finding
from checks.quality._common import JS_FILES, code_only, evidence, line_no, match_close, src_files

_SCRIPTS = re.compile(r"(^|/)(scripts?|bin|tools|cli|seeds?|migrations?)/", re.I)


def _f(check, rel, n, text, sev, problem, fix, conf, refs=()):
    return Finding(axis="qualite", check_id=check, severity=sev, file=rel, line=n,
                   evidence=evidence(text, n), problem=problem, fix=fix, refs=list(refs), confidence=conf)


# ---------------------------------------------------------------- console.log oublié

CONSOLE = re.compile(r"\bconsole\.(log|debug|trace|dir|table)\s*\(")
LISTEN = re.compile(r"\.listen\s*\(")


def run_console(files, ctx):
    out = []
    for rel in src_files(files):
        if _SCRIPTS.search(rel):
            continue  # scripts d'administration : la sortie console est voulue
        text = ctx.read(rel)
        code = code_only(text)
        # callbacks de app.listen(...) : le message de démarrage est légitime
        allowed = []
        for m in LISTEN.finditer(code):
            close = match_close(code, m.end() - 1)
            if close > 0:
                allowed.append((m.start(), close))
        for m in CONSOLE.finditer(code):
            if any(a <= m.start() <= b for a, b in allowed):
                continue
            n = line_no(text, m.start())
            out.append(_f("quality.console_log", rel, n, text, "mineure",
                          f"`console.{m[1]}` de débogage laissé dans le code livré : bruit dans les journaux, "
                          "voire fuite de données dans la console du navigateur",
                          "Supprimer l'appel ou le remplacer par un logger à niveaux (pino, winston) désactivé en production",
                          0.9))
    return out


# ---------------------------------------------------------------- var

VAR = re.compile(r"(?<![\w$.])var\s+[\w$]")


def run_var(files, ctx):
    out = []
    for rel in src_files(files):
        text = ctx.read(rel)
        hits = list(VAR.finditer(code_only(text)))
        if not hits:
            continue
        n = line_no(text, hits[0].start())
        out.append(_f("quality.var", rel, n, text, "mineure",
                      f"{len(hits)} déclaration(s) `var` dans ce fichier : portée de fonction et remontée (hoisting) "
                      "source de bugs, variables globales implicites",
                      "Remplacer `var` par `const` (ou `let` si la variable est réaffectée) dans tout le fichier",
                      0.95))
    return out


# ---------------------------------------------------------------- == / !=

LOOSE = re.compile(r"(?<![=!<>])(==|!=)(?!=)\s*(?P<rhs>[^\s;)]*)")


def run_loose_eq(files, ctx):
    out = []
    for rel in src_files(files):
        text = ctx.read(rel)
        for m in LOOSE.finditer(code_only(text)):
            if m["rhs"] in ("null", "undefined"):
                continue  # `x == null` : idiome accepté (null ou undefined)
            n = line_no(text, m.start())
            out.append(_f("quality.egalite_faible", rel, n, text, "mineure",
                          f"Comparaison `{m[1]}` avec conversion implicite de type (`'0' == 0` vaut true)",
                          f"Utiliser `{m[1]}=` pour une comparaison stricte",
                          0.9))
    return out


# ---------------------------------------------------------------- TODO / FIXME

TODO = re.compile(r"(?://|/\*|<!--|<%#|^\s*\*|^\s*#)\s*.*?\b(TODO|FIXME|XXX|HACK)\b", re.M)


def run_todo(files, ctx):
    out = []
    for rel in src_files(files):
        text = ctx.read(rel)
        for m in TODO.finditer(text):
            n = line_no(text, m.start(1))
            out.append(_f("quality.todo", rel, n, text, "mineure",
                          f"Marqueur `{m[1]}` : travail inachevé laissé dans le code livré",
                          "Terminer le correctif ou le transformer en ticket, puis supprimer le commentaire",
                          0.85))
    return out


# ---------------------------------------------------------------- require / import inutilisés

REQ = re.compile(
    r"(?:const|let|var)\s+(?:(?P<name>[\w$]+)|\{(?P<names>[^}]*)\})\s*=\s*require\s*\(\s*[\"'][^\"']*[\"']\s*\)[\w$.]*"
    r"|import\s+(?:(?P<iname>[\w$]+)\s*(?:,\s*\{(?P<inames2>[^}]*)\})?|\{(?P<inames>[^}]*)\}|\*\s+as\s+(?P<ns>[\w$]+))\s+from\s+[\"']")


def _names(m):
    out = [m["name"], m["iname"], m["ns"]]
    for grp in (m["names"], m["inames"], m["inames2"]):
        for part in (grp or "").split(","):
            part = part.strip()
            if part:
                out.append(re.split(r"\s*(?::|\bas\b)\s*", part)[-1].strip())
    return [x for x in out if x]


def run_unused_import(files, ctx):
    out = []
    for rel in src_files(files):
        if rel.endswith((".ts", ".tsx")):
            continue  # imports de types : trop de faux positifs sans analyse TS
        text = ctx.read(rel)
        code = code_only(text)
        # code_only blanchit les chaînes : on cherche sur le texte d'origine pour garder les chemins
        for m in REQ.finditer(text):
            if code[m.start()] == " ":
                continue  # dans un commentaire
            rest = code[:m.start()] + " " * (m.end() - m.start()) + code[m.end():]
            for name in _names(m):
                if re.search(r"(?<![\w$])(?:(?<=\.\.\.)|(?<!\.))" + re.escape(name) + r"(?![\w$])", rest):
                    continue
                # utilisé dans un gabarit `${name}` (blanchi par code_only)
                if re.search(r"\$\{[^}]*(?<![\w$.])" + re.escape(name) + r"(?![\w$])", text):
                    continue
                n = line_no(text, m.start())
                out.append(_f("quality.import_inutilise", rel, n, text, "mineure",
                              f"`{name}` est importé mais jamais utilisé : dépendance et chargement inutiles, code mort",
                              f"Supprimer l'import de `{name}` (et la dépendance du package.json si plus rien ne l'utilise)",
                              0.9))
    return out


# ---------------------------------------------------------------- await dans une boucle

LOOP = re.compile(r"\b(?:for|while)\s*\(")
FUNC = re.compile(r"\bfunction\b[^{]*\{|=>\s*\{")


def run_await_loop(files, ctx):
    out = []
    for rel in src_files(files):
        text = ctx.read(rel)
        code = code_only(text)
        seen = set()
        for m in LOOP.finditer(code):
            head_close = match_close(code, m.end() - 1)
            if head_close < 0 or "await" in code[m.start():m.end()]:
                continue
            # `for await (...)` est voulu
            if re.search(r"\bfor\s+await\s*$", code[:m.end() - 1]):
                continue
            k = head_close + 1
            while k < len(code) and code[k].isspace():
                k += 1
            if k >= len(code) or code[k] != "{":
                continue
            bend = match_close(code, k)
            if bend < 0:
                continue
            body = code[k:bend]
            # zones de fonctions imbriquées (callbacks) : leur await ne bloque pas la boucle
            nested = []
            for f in FUNC.finditer(body):
                e = match_close(body, f.end() - 1)
                if e > 0:
                    nested.append((f.start(), e))
            for a in re.finditer(r"\bawait\b", body):
                if any(s <= a.start() <= e for s, e in nested):
                    continue
                pos = k + a.start()
                n = line_no(text, pos)
                if n in seen:
                    break
                seen.add(n)
                out.append(_f("quality.await_boucle", rel, n, text, "majeure",
                              "`await` dans une boucle : les appels (réseau, base) partent un par un, le temps de réponse "
                              "croît avec le nombre d'éléments (N+1)",
                              "Lancer les appels en parallèle : `await Promise.all(liste.map(async (x) => { ... }))`, "
                              "ou mettre le résultat en cache / le stocker en base",
                              0.85))
                break
    return out


CHECKS = [
    Check(id="quality.console_log", axis="qualite", kind="static", applies_to=JS_FILES, run=run_console),
    Check(id="quality.var", axis="qualite", kind="static", applies_to=JS_FILES, run=run_var),
    Check(id="quality.egalite_faible", axis="qualite", kind="static", applies_to=JS_FILES, run=run_loose_eq),
    Check(id="quality.todo", axis="qualite", kind="static",
          applies_to=JS_FILES + ["*.py", "*.ejs", "*.html", "*.css", "*.php", "*.java", "*.go", "*.rb"], run=run_todo),
    Check(id="quality.import_inutilise", axis="qualite", kind="static", applies_to=JS_FILES, run=run_unused_import),
    Check(id="quality.await_boucle", axis="qualite", kind="static", applies_to=JS_FILES, run=run_await_loop),
]
