"""Données personnelles écrites dans les journaux (console.log, print, logger...). RGPD art. 5.1.c, 5.1.f et 32 ; CWE-532."""
from __future__ import annotations

import re

from core.contracts import Check, Finding
from checks.rgpd._common import CODE_FILES, is_test, line_of, strip_strings

# Appel de journalisation, tous langages courants ; group(1) = début des arguments
LOG_CALL = re.compile(
    r"(?:\bconsole\.(?:log|info|debug|warn|error|trace|dir)|\b(?:logger|log|logging|winston|pino|bunyan|app\.logger|this\.logger|Log)"
    r"\.(?:info|debug|warn|warning|error|trace|verbose|log|critical|fatal)|(?<![\w.])print|\berror_log|\bvar_dump|\bprint_r"
    r"|\bSystem\.out\.println|\bConsole\.WriteLine|\bputs|\bfmt\.Print(?:ln|f)?|\blog\.Print(?:ln|f)?)\s*\(")

SECRET = re.compile(r"(?:password|passwd|mot_?de_?passe|motdepasse|\bmdp\b|\bpwd\b|\bpass\b|passphrase|\bpin\b|\bcvv\b|card_?number|numero_?carte|\biban\b)", re.I)
PERSONAL = re.compile(
    r"(?:\bemail|\be_?mail\b|\bmail\b|courriel|telephone|t[ée]l[ée]phone|\bphone|\btel\b|\bmobile\b|portable|adresse\b|\baddress"
    r"|date_?(?:de_?)?naissance|birth_?date|\bdob\b|\bssn\b|num[ée]ro_?(?:secu|securite_sociale)|\bnir\b"
    r"|first_?name|last_?name|\bnom\b|pr[ée]nom|\bfullname\b|\bip_?address\b)(?!\w*\s*\()", re.I)
# Objet entier de la requête ou de l'utilisateur : contient tout ce que l'utilisateur a saisi
WHOLE = re.compile(r"\b(?:req|request|ctx\.request)\.(?:body|form|POST|data|json|values)\b(?!\s*\.|\s*\[)|\$_(?:POST|REQUEST)\b(?!\s*\[)"
                   , re.I)
USER_OBJ = re.compile(r"(?:user|utilisateur|membre|customer)", re.I)  # argument passé seul : l'objet entier
_STRING = re.compile(r"""`(?:\\.|[^`\\])*`|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'""")


def _args(text: str, start: int) -> str:
    """Arguments de l'appel jusqu'à la parenthèse fermante (sans dépasser 400 caractères)."""
    depth, i = 1, start
    end = min(len(text), start + 400)
    while i < end and depth:
        c = text[i]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        i += 1
    return text[start:i - 1] if depth == 0 else text[start:end]


def run(files, ctx):
    out = []
    for rel in files:
        if is_test(rel) or re.search(r"(^|/)(scripts?|seeds?|migrations?)/", rel):
            continue
        text = ctx.read(rel)
        lines = text.split("\n")
        for m in LOG_CALL.finditer(text):
            n = line_of(text, m.start())
            if re.match(r"\s*(//|#|\*|/\*)", lines[n - 1]):
                continue  # ligne commentée
            args = strip_strings(_args(text, m.end()))
            if SECRET.search(args):
                sev, what, conf = "critique", "un mot de passe ou une donnée bancaire", 0.9
            elif WHOLE.search(args):
                sev, what, conf = "majeure", "l'objet complet saisi par l'utilisateur (identité, e-mail, mot de passe...)", 0.8
            elif any(USER_OBJ.fullmatch(a.strip()) for a in _STRING.sub('""', _args(text, m.end())).split(",")):
                sev, what, conf = "majeure", "l'objet utilisateur complet (e-mail, nom, hash du mot de passe...)", 0.6
            elif PERSONAL.search(args):
                sev, what, conf = "majeure", "une donnée personnelle (e-mail, téléphone, nom, adresse...)", 0.8
            else:
                continue
            out.append(Finding(
                axis="rgpd", check_id="rgpd.donnees_perso_logs", severity=sev,
                file=rel, line=n, evidence=lines[n - 1].strip(),
                problem=f"Le journal reçoit {what} en clair : les logs sont copiés, conservés sans limite et lus "
                        "par des personnes non habilitées (fuite et conservation excessive)",
                fix="Ne journaliser qu'un identifiant technique (ex. `user.id`) ou masquer la valeur "
                    "(`a***@domaine.fr`) ; ne jamais journaliser de mot de passe ni le corps complet d'une requête",
                refs=["RGPD art. 5.1.c", "RGPD art. 32", "CWE-532"], confidence=conf))
    return out


CHECKS = [
    Check(id="rgpd.donnees_perso_logs", axis="rgpd", kind="static", applies_to=CODE_FILES,
          params={"priorite": 1}, run=run, refs=["RGPD art. 32", "CWE-532"]),
]
