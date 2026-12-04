"""Path traversal / inclusion de fichier : chemin construit avec une entrée utilisateur (CWE-22, CWE-98, OWASP A01)."""
from __future__ import annotations

import re

from core.contracts import Check, Finding
from checks.secu._common import JS_FILES, PHP_FILES, PY_FILES, USER_INPUT, is_test, scan, user_input

SINK = re.compile(
    r"(?:fs\.\w*(?:readFile|createReadStream|writeFile|appendFile|unlink|rm|readdir)\w*|res\.(?:sendFile|download|attachment)"
    r"|\bopen|send_file|send_from_directory|FileResponse|os\.remove"
    r"|(?<![\w>:])(?:include|require|include_once|require_once|file_get_contents|readfile|fopen|file|unlink))\s*\(?(?P<a>[^;\n]*)")
PATH_BUILD = re.compile(r"path\.(?:join|resolve)\s*\((?P<a>[^)\n]*)\)|os\.path\.join\s*\((?P<b>[^)\n]*)\)")
GUARD = re.compile(r"path\.basename|os\.path\.basename|secure_filename|basename\s*\(|\.startsWith\s*\(|realpath|normalize\([^)]*\)\s*\.startsWith|commonpath|is_relative_to", re.I)


def run(files, ctx):
    out, seen = [], set()
    for rel, n, text, m, full in scan(ctx, [f for f in files if not is_test(f)], SINK):
        a = m["a"]
        if "(" not in m.group() and not rel.endswith(".php"):
            continue
        lines = full.split("\n")
        window = "\n".join(lines[max(0, n - 6):n])
        # argument direct ou variable construite par path.join(..., req.x) juste au-dessus
        cand = USER_INPUT.search(a)
        conf = 1.0 if cand else None
        if not cand:
            arg = re.match(r"\s*\(?\s*([\$\w.]+)", a)
            if arg:
                c = user_input(arg.group(1), window)
                conf = c if c and c >= 0.95 else None
            for pb in PATH_BUILD.finditer(a + "\n" + window):
                args = pb["a"] or pb["b"] or ""
                if USER_INPUT.search(args) or any((user_input(x, full) or 0) >= 0.95
                                                  for x in re.findall(r"[$A-Za-z_][\w$.]*", args)):
                    conf = 0.95
        if not conf or GUARD.search(window + text) or (rel, n) in seen:
            continue
        seen.add((rel, n))
        out.append(Finding(
            axis="securite", check_id="secu.path_traversal", severity="critique",
            file=rel, line=n, evidence=text,
            problem="Chemin de fichier construit avec une entrée utilisateur : `../` permet de lire ou écrire n'importe quel fichier du serveur (.env, clés…)",
            fix="Ne garder que le nom (`path.basename(nom)`), puis vérifier que `path.resolve(DOSSIER, nom)` commence bien par DOSSIER ; idéalement une liste blanche de fichiers",
            refs=["CWE-22", "OWASP A01"], confidence=conf))
    return out


CHECK = Check(id="secu.path_traversal", axis="securite", kind="static",
              applies_to=JS_FILES + PY_FILES + PHP_FILES, run=run, params={"priorite": 1}, refs=["CWE-22"])
