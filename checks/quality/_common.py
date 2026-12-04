"""Outils partagés des checks qualité (préfixe _ : ignoré par le registre)."""
from __future__ import annotations

import re

from checks.secu._common import JS_FILES, is_test  # noqa: F401  (réexportés)

_REGEX_PREV = set("(,=:[!&|?{};+-*%<>~^") | {""}


def code_only(text: str) -> str:
    """Texte de même longueur où commentaires, chaînes et regex sont remplacés par des espaces.

    Les retours à la ligne sont conservés : positions et numéros de ligne restent valides.
    Les guillemets restent visibles ; le contenu des chaînes et gabarits est blanchi.
    """
    out = list(text)
    i, n = 0, len(text)
    prev = ""  # dernier caractère significatif hors espaces

    def blank(a, b):
        for k in range(a, b):
            if out[k] != "\n":
                out[k] = " "

    while i < n:
        c = text[i]
        two = text[i:i + 2]
        if two == "//":
            j = text.find("\n", i)
            j = n if j < 0 else j
            blank(i, j)
            i = j
            continue
        if two == "/*":
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            blank(i, j)
            i = j
            continue
        if c in "\"'`":
            j = i + 1
            while j < n and text[j] != c:
                if text[j] == "\\":
                    j += 1
                elif c != "`" and text[j] == "\n":
                    break
                j += 1
            blank(i + 1, min(j, n))
            i = j + 1
            prev = c
            continue
        if c == "/" and prev in _REGEX_PREV:
            j = i + 1
            in_class = False
            while j < n and text[j] != "\n":
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == "[":
                    in_class = True
                elif text[j] == "]":
                    in_class = False
                elif text[j] == "/" and not in_class:
                    break
                j += 1
            if j < n and text[j] == "/":
                blank(i + 1, j)
                i = j + 1
                prev = "/"
                continue
        if not c.isspace():
            prev = c
        i += 1
    return "".join(out)


def match_close(code: str, start: int) -> int:
    """Index du caractère fermant ({ ( [) qui correspond à l'ouvrant en `start` ; -1 si absent."""
    pairs = {"{": "}", "(": ")", "[": "]"}
    opener = code[start]
    closer = pairs[opener]
    depth = 0
    for k in range(start, len(code)):
        if code[k] == opener:
            depth += 1
        elif code[k] == closer:
            depth -= 1
            if depth == 0:
                return k
    return -1


def line_no(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def evidence(text: str, n: int) -> str:
    return text.split("\n")[n - 1].strip()


def src_files(files):
    """Fichiers de code hors tests, fixtures et fichiers minifiés."""
    return [f for f in files if not is_test(f) and not f.endswith((".min.js", ".bundle.js"))]
