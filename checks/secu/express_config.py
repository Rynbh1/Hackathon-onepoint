"""Configuration Express : helmet, CORS, cookies/session, dossier statique. OWASP A05."""
from __future__ import annotations

import re

from core.contracts import Check, Finding
from checks.secu._common import JS_FILES, is_test, scan

APP = re.compile(r"(?:const|let|var)\s+\w+\s*=\s*express\s*\(\s*\)")


def _src(files):
    return [f for f in files if not is_test(f)]


def run_helmet(files, ctx):
    files = _src(files)
    if any(re.search(r"""require\(\s*["']helmet["']\)|from\s+["']helmet["']""", ctx.read(f)) for f in files):
        return []
    return [Finding(
        axis="securite", check_id="secu.helmet_absent", severity="majeure",
        file=rel, line=n, evidence=text,
        problem="Application Express sans helmet : en-têtes de sécurité absents (CSP, X-Frame-Options, HSTS, nosniff) et X-Powered-By exposé",
        fix="npm i helmet, puis `app.use(helmet())` juste après la création de l'application",
        refs=["OWASP A05", "CWE-693"], confidence=0.95)
        for rel, n, text, _, _ in scan(ctx, files, APP)]


CORS = re.compile(
    r"""cors\(\s*\)|origin\s*:\s*(?:["']\*["']|true)\b|["']Access-Control-Allow-Origin["']\s*,\s*["']\*["']|Access-Control-Allow-Origin["']?\s*:\s*["']\*["']""")


def run_cors(files, ctx):
    return [Finding(
        axis="securite", check_id="secu.cors_permissif", severity="majeure",
        file=rel, line=n, evidence=text,
        problem="CORS ouvert à toutes les origines : n'importe quel site peut appeler l'API depuis le navigateur d'un utilisateur",
        fix="Restreindre à une liste blanche : `cors({ origin: ['https://mon-domaine.fr'], credentials: true })`",
        refs=["CWE-942", "OWASP A05"], confidence=0.9)
        for rel, n, text, _, _ in scan(ctx, _src(files), CORS)]


HTTPONLY_OFF = re.compile(r"httpOnly\s*:\s*false", re.I)
SECURE_OFF = re.compile(r"\bsecure\s*:\s*false")
SESSION = re.compile(r"(?:session|cookieSession)\s*\(\s*\{")
RES_COOKIE = re.compile(r"res\.cookie\s*\((?P<args>[^;]*)\)")


def run_cookies(files, ctx):
    out = []
    files = _src(files)
    mk = lambda rel, n, text, sev, pb, fx, conf=0.95: Finding(
        axis="securite", check_id="secu.cookie_session", severity=sev, file=rel, line=n, evidence=text,
        problem=pb, fix=fx, refs=["CWE-1004", "CWE-614", "OWASP A05"], confidence=conf)
    for rel, n, text, _, _ in scan(ctx, files, HTTPONLY_OFF):
        out.append(mk(rel, n, text, "majeure",
                      "Cookie sans HttpOnly : un script injecté (XSS) peut lire et voler le cookie de session",
                      "Mettre `httpOnly: true` (valeur par défaut d'express-session : supprimer la ligne)"))
    for rel, n, text, _, _ in scan(ctx, files, SECURE_OFF):
        out.append(mk(rel, n, text, "majeure",
                      "Cookie sans Secure : il circule en clair sur HTTP et peut être intercepté",
                      "Mettre `secure: true` en production (avec `app.set('trust proxy', 1)` derrière un proxy) et `sameSite: 'lax'`"))
    for rel, n, text, m, full in scan(ctx, files, SESSION):
        block = full[m.end():m.end() + 600]
        if "cookie" not in block.split("})")[0]:
            out.append(mk(rel, n, text, "majeure",
                          "Session sans options de cookie explicites (secure, sameSite, maxAge)",
                          "Ajouter `cookie: { httpOnly: true, secure: true, sameSite: 'lax', maxAge: 3600000 }`", 0.7))
    for rel, n, text, m, _ in scan(ctx, files, RES_COOKIE):
        if not re.search(r"httpOnly\s*:\s*true", m["args"], re.I):
            out.append(mk(rel, n, text, "majeure",
                          "res.cookie() sans httpOnly : cookie lisible par JavaScript",
                          "Passer `{ httpOnly: true, secure: true, sameSite: 'lax' }` en troisième argument", 0.8))
    return out


STATIC_ROOT = re.compile(r"""express\.static\(\s*(?:__dirname|["']\.\/?["']|process\.cwd\(\)|path\.(?:join|resolve)\(\s*__dirname\s*\))\s*[,)]""")


def run_static(files, ctx):
    return [Finding(
        axis="securite", check_id="secu.static_racine", severity="critique",
        file=rel, line=n, evidence=text,
        problem="express.static sert la racine du projet : .env, base SQLite, code serveur et package.json sont téléchargeables",
        fix="Servir uniquement le dossier public : `app.use(express.static(path.join(__dirname, 'public')))`",
        refs=["CWE-538", "OWASP A05"], confidence=0.95)
        for rel, n, text, _, _ in scan(ctx, _src(files), STATIC_ROOT)]


CHECKS = [
    Check(id="secu.helmet_absent", axis="securite", kind="static", applies_to=JS_FILES, params={"priorite": 2}, run=run_helmet, refs=["OWASP A05"]),
    Check(id="secu.cors_permissif", axis="securite", kind="static", applies_to=JS_FILES, params={"priorite": 2}, run=run_cors, refs=["CWE-942"]),
    Check(id="secu.cookie_session", axis="securite", kind="static", applies_to=JS_FILES, params={"priorite": 2}, run=run_cookies, refs=["CWE-1004"]),
    Check(id="secu.static_racine", axis="securite", kind="static", applies_to=JS_FILES, params={"priorite": 1}, run=run_static, refs=["CWE-538"]),
]
