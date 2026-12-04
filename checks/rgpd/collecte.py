"""Collecte par formulaire : consentement pré-coché, données personnelles dans l'URL, envoi en HTTP.
RGPD art. 4.11 et 7 (consentement, CJUE Planet49 C-673/17), art. 5.1.f et 32 (sécurité) ; CWE-598, CWE-319."""
from __future__ import annotations

import re

from core.contracts import Check, Finding
from checks.rgpd._common import CODE_FILES, PAGE_FILES, is_test, line_of, scan

INPUT = re.compile(r"<input\b[^>]*>", re.I | re.S)

# ---------------------------------------------------------------- 1. case de consentement pré-cochée
CHECKBOX = re.compile(r"""\btype\s*=\s*["'{]?\s*["']?checkbox\b""", re.I)
PRECHECKED = re.compile(r"""(?:^|\s)(?:checked|defaultChecked)(?:\s*=\s*(?:["']?(?:checked|true)["']?|\{\s*true\s*\}))?(?=[\s/>]|$)""", re.I)
CONSENT_NAME = re.compile(
    r"""\b(?:name|id|v-model|formControlName)\s*=\s*["'{][^"'}]*(?:consent|newsletter|opt[-_]?in|optin|cgu|cgv|terms|conditions|accept"""
    r"""|marketing|partenaires?|partners?|offres?|promo|rgpd|gdpr|privacy|confidentialit|communication|prospection|commercial|abonnement|subscribe)""",
    re.I)


def run_prechecked(files, ctx):
    out = []
    for rel, n, text, m, full in scan(ctx, [f for f in files if not is_test(f)], INPUT):
        tag = m.group(0)
        if not (CHECKBOX.search(tag) and PRECHECKED.search(tag[6:]) and CONSENT_NAME.search(tag)):
            continue
        out.append(Finding(
            axis="rgpd", check_id="rgpd.consentement_precoche", severity="majeure",
            file=rel, line=n, evidence=text,
            problem="Case de consentement cochée par défaut : un consentement par « case pré-cochée » n'est ni libre ni "
                    "univoque, il est donc nul (CJUE Planet49) ; les données collectées sur cette base sont illicites",
            fix="Retirer l'attribut `checked` : la case doit être décochée par défaut et l'action positive de la personne "
                "doit être enregistrée (date, texte accepté) ; ne pas lier l'acceptation des CGU au consentement marketing",
            refs=["RGPD art. 4.11", "RGPD art. 7", "CJUE C-673/17 Planet49"], confidence=0.9))
    return out


# ---------------------------------------------------------------- 6. données personnelles dans l'URL
FORM = re.compile(r"<form\b(?P<attrs>[^>]*)>(?P<body>.*?)</form>", re.I | re.S)
GET_METHOD = re.compile(r"""\bmethod\s*=\s*["']?get\b""", re.I)
SENSITIVE_FIELD = re.compile(
    r"""\btype\s*=\s*["']?(?P<t>password|email|tel)\b"""
    r"""|\bname\s*=\s*["'](?P<n>password|passwd|mot_?de_?passe|motdepasse|mdp|pwd|e?mail|courriel|t[ée]l[ée]phone|telephone|phone|tel|nir|num_secu|iban|date_?(?:de_?)?naissance|birth_?date)["']""",
    re.I)
URL_PARAM = re.compile(
    r"""[?&](?P<p>password|passwd|mot_?de_?passe|motdepasse|mdp|pwd|e?mail|courriel|telephone|phone|tel|nir|iban)=(?:["'`]\s*\+|\$\{|\{)""",
    re.I)
PWD = re.compile(r"pass|mot|mdp|pwd", re.I)


def _finding(rel, n, text, what, pwd):
    return Finding(
        axis="rgpd", check_id="rgpd.donnees_dans_url", severity="critique" if pwd else "majeure",
        file=rel, line=n, evidence=text,
        problem=f"{what} passe dans l'URL : elle est enregistrée dans l'historique du navigateur, les journaux du "
                "serveur et des proxys, et transmise aux sites tiers via l'en-tête Referer",
        fix="Envoyer ces données dans le corps d'une requête POST (formulaire `method=\"post\"`, `fetch` avec `body`), "
            "jamais en paramètre d'URL",
        refs=["RGPD art. 32", "CWE-598"], confidence=0.85)


def run_url(files, ctx):
    out = []
    files = [f for f in files if not is_test(f)]
    for rel, _, _, m, full in scan(ctx, [f for f in files if re.search(r"\.(html?|ejs|hbs|handlebars|pug|njk|twig|php|vue|svelte|jsx|tsx|erb|jinja2?|j2|cshtml|astro)$", f, re.I)], FORM):
        if not GET_METHOD.search(m.group("attrs")):
            continue
        f = SENSITIVE_FIELD.search(m.group("body"))
        if not f:
            continue
        field = (f.group("t") or f.group("n")).lower()
        n = line_of(full, m.start("body") + f.start())
        out.append(_finding(rel, n, full.split("\n")[n - 1].strip(),
                            f"Le formulaire est envoyé en GET : la donnée « {field} »", bool(PWD.search(field))))
    for rel, n, text, m, _ in scan(ctx, [f for f in files if not f.endswith((".html", ".htm"))], URL_PARAM):
        p = m.group("p").lower()
        out.append(_finding(rel, n, text, f"La donnée personnelle « {p} »", bool(PWD.search(p))))
    return out


# ---------------------------------------------------------------- 7. formulaire envoyé en HTTP
HTTP_ACTION = re.compile(r"""<form\b[^>]*\baction\s*=\s*["']http://(?!localhost|127\.|0\.0\.0\.0|\[::1\]|[^"'/]*\.(?:local|test|example)\b)([^"'/]+)""", re.I | re.S)


def run_http(files, ctx):
    out = []
    for rel, n, text, m, _ in scan(ctx, [f for f in files if not is_test(f)], HTTP_ACTION):
        out.append(Finding(
            axis="rgpd", check_id="rgpd.formulaire_http", severity="majeure",
            file=rel, line=n, evidence=text,
            problem=f"Le formulaire est envoyé en clair vers `http://{m.group(1)}` : les données saisies circulent sans "
                    "chiffrement et peuvent être lues ou modifiées sur le réseau (Wi-Fi public, proxy)",
            fix="Utiliser une URL `https://` (ou relative) et activer HSTS sur le serveur",
            refs=["RGPD art. 32", "CWE-319"], confidence=0.9))
    return out


CHECKS = [
    Check(id="rgpd.consentement_precoche", axis="rgpd", kind="static", applies_to=PAGE_FILES,
          params={"priorite": 1}, run=run_prechecked, refs=["RGPD art. 7"]),
    Check(id="rgpd.donnees_dans_url", axis="rgpd", kind="static", applies_to=PAGE_FILES + CODE_FILES,
          params={"priorite": 1}, run=run_url, refs=["CWE-598"]),
    Check(id="rgpd.formulaire_http", axis="rgpd", kind="static", applies_to=PAGE_FILES,
          params={"priorite": 1}, run=run_http, refs=["CWE-319"]),
]
