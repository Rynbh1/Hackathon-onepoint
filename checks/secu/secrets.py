"""Secrets : .env commité, secrets en dur dans le code (CWE-798, CWE-540, OWASP A07/A05)."""
from __future__ import annotations

import re
from pathlib import PurePosixPath

from core.contracts import Check, Finding
from checks.secu._common import is_test, scan

ENV_OK = re.compile(r"\.(example|sample|template|dist|defaults?)$", re.I)
SENSITIVE_KEY = re.compile(r"(SECRET|PASSWORD|PASSWD|PWD|TOKEN|API_?KEY|_KEY|CLE|PRIVATE|CREDENTIAL|DATABASE_URL|DSN)", re.I)
PLACEHOLDER = re.compile(r"(remplacer|changeme|change-me|change_me|example|exemple|your[_-]|xxx|<[^>]+>|\.\.\.|todo|dummy|placeholder|test-uniquement)", re.I)


def _env_files(ctx):
    for f in ctx.inventory["files"]:
        name = PurePosixPath(f["path"]).name
        if (name == ".env" or name.startswith(".env.")) and not ENV_OK.search(name) and not f["binary"]:
            yield f["path"]


def run_env(files, ctx):
    out = []
    for rel in _env_files(ctx):
        lines = ctx.read(rel).split("\n")
        keys = [l.split("=", 1)[0].strip() for l in lines if "=" in l and not l.lstrip().startswith("#")]
        sensibles = [k for k in keys if SENSITIVE_KEY.search(k)]
        out.append(Finding(
            axis=CHECK_ENV.axis, check_id=CHECK_ENV.id, severity="critique",
            file=rel, line=None, evidence=rel,
            problem=f"Fichier {rel} versionné : ses secrets ({', '.join(sensibles) or ', '.join(keys[:4])}) "
                    "sont lisibles par toute personne ayant accès au dépôt et à son historique",
            fix="Retirer le fichier (git rm --cached), ajouter `.env` au .gitignore, fournir un .env.example "
                "sans valeurs et révoquer/régénérer chaque secret exposé",
            refs=list(CHECK_ENV.refs)))
    return out


# NOM_SENSIBLE = "valeur" / nomSensible: 'valeur'
ASSIGN = re.compile(
    r"""(?P<key>[\w$.-]*(?:secret|password|passwd|motdepasse|mot_de_passe|mdp|api_?key|apikey|token|jeton|private_?key|access_?key|client_?secret)[\w$.-]*)["']?\s*[:=]\s*["'`](?P<val>[^"'`\n]{6,})["'`]""",
    re.I)
# process.env.SESSION_SECRET || "valeur en dur"
FALLBACK = re.compile(r"""process\.env\.(?P<key>\w+)\s*(?:\|\||\?\?)\s*["'`](?P<val>[^"'`\n]{4,})["'`]""")
# formats de jetons connus
TOKENS = re.compile(
    r"(?P<val>AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{30,}|sk_live_[A-Za-z0-9]{16,}|sk-[A-Za-z0-9_-]{32,}"
    r"|xox[abposr]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\b[a-z]{2,}_live_[A-Za-z0-9]{16,})")


def _skip(val: str) -> bool:
    return bool(PLACEHOLDER.search(val)) or val.startswith(("$2a$", "$2b$", "$2y$", "$argon2"))


def run_hardcoded(files, ctx):
    out, seen = [], set()
    files = [f for f in files if not is_test(f)]

    def add(rel, n, text, problem, conf=0.9):
        if (rel, n) in seen:
            return
        seen.add((rel, n))
        out.append(Finding(
            axis=CHECK_HARD.axis, check_id=CHECK_HARD.id, severity="critique",
            file=rel, line=n, evidence=text, problem=problem,
            fix="Lire la valeur depuis une variable d'environnement sans valeur par défaut "
                "(arrêter l'application si elle manque), puis révoquer et régénérer le secret exposé",
            refs=list(CHECK_HARD.refs), confidence=conf))

    for rel, n, text, m, _ in scan(ctx, files, FALLBACK):
        if SENSITIVE_KEY.search(m["key"]) and not _skip(m["val"]):
            add(rel, n, text, f"Valeur de repli en dur pour {m['key']} : si la variable manque, "
                               "le secret publié dans le code est utilisé (jetons/sessions forgeables, accès aux services)")
    for rel, n, text, m, _ in scan(ctx, files, TOKENS):
        add(rel, n, text, "Clé ou jeton d'API écrit en dur dans le code source", 0.95)
    for rel, n, text, m, _ in scan(ctx, files, ASSIGN):
        if _skip(m["val"]) or "process.env" in text or re.fullmatch(r"[\w.]+\(.*", m["val"]):
            continue
        add(rel, n, text, f"Secret écrit en dur ({m['key']}) dans le code source", 0.8)
    return out


CHECK_ENV = Check(id="secu.env_commite", axis="securite", kind="static", applies_to=["*"],
                  params={"priorite": 1}, run=run_env, refs=["CWE-540", "OWASP A05"])
CHECK_HARD = Check(id="secu.secret_en_dur", axis="securite", kind="static",
                   applies_to=["*.js", "*.mjs", "*.cjs", "*.ts", "*.jsx", "*.tsx", "*.py", "*.php",
                               "*.json", "*.yml", "*.yaml", "*.ejs", "*.html"],
                   params={"priorite": 1}, run=run_hardcoded, refs=["CWE-798", "OWASP A07"])
CHECKS = [CHECK_ENV, CHECK_HARD]
