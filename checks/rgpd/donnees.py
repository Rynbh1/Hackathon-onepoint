"""Données personnelles exposées, transmises à des tiers ou commitées. RGPD art. 5.1.c (minimisation), 25, 28, 32, 44."""
from __future__ import annotations

import re

from core.contracts import Check, Finding
from checks.rgpd._common import is_test, line_of, scan, strip_strings

JS = ["*.js", "*.mjs", "*.cjs", "*.ts"]

# ---------------------------------------------------------------- exposition sans authentification
ROUTE = re.compile(r"""^[ \t]*(?:app|router|\w+Router|api)\.(get|post|all)\s*\(\s*["'`]([^"'`]*)["'`]\s*,(.*)""", re.M)
CONTACT_COL = re.compile(r"\b(?:\w+\.)?(email|e_mail|courriel|telephone|t[ée]l[ée]phone|phone|tel|mobile|portable|adresse|address"
                         r"|date_naissance|birth_?date|dob|num_secu|iban)\b", re.I)
SELECT = re.compile(r"SELECT\s+(?P<cols>(?:(?!\bFROM\b).){1,600}?)\s+FROM\b", re.I | re.S)
AUTH = re.compile(r"\b(?:req\.(?:session\.\w+|user|utilisateur|auth|isAuthenticated)|isAuthenticated|ensureAuth\w*|requireAuth\w*|auth\w*"
                  r"|authentifi\w*|verif\w*Token|passport\.authenticate|jwt|protect\w*|checkAuth\w*|isLogged\w*|estConnect\w*|connecte)\b", re.I)


def _block(text: str, start: int) -> str:
    """Corps de la route : jusqu'à la prochaine déclaration de route ou 4000 caractères."""
    nxt = ROUTE.search(text, start + 1)
    return text[start:nxt.start() if nxt else min(len(text), start + 4000)]


def run_exposure(files, ctx):
    out = []
    for rel in files:
        if is_test(rel):
            continue
        text = ctx.read(rel)
        lines = text.split("\n")
        for r in ROUTE.finditer(text):
            if r.group(1).lower() != "get":
                continue
            middlewares = r.group(3).split("function")[0].split("=>")[0].split("async")[0]
            body = _block(text, r.start())
            if AUTH.search(middlewares) or AUTH.search(body):
                continue
            for s in SELECT.finditer(body):
                cols = s.group("cols")
                if cols.strip() == "*":
                    continue
                found = sorted({c.group(1).lower() for c in CONTACT_COL.finditer(cols)})
                if not found:
                    continue
                n = line_of(text, r.start() + s.start())
                out.append(Finding(
                    axis="rgpd", check_id="rgpd.exposition_donnees", severity="majeure",
                    file=rel, line=n, evidence=lines[n - 1].strip(),
                    problem=f"La route publique `GET {r.group(2)}` (sans contrôle de connexion) lit "
                            f"{', '.join(found)} des personnes : ces coordonnées sont servies à n'importe quel visiteur "
                            "ou robot (aspiration, démarchage) alors que la page n'en a pas besoin",
                    fix="Ne sélectionner que les colonnes nécessaires à l'affichage public (ex. prénom) ; réserver les "
                        "coordonnées aux utilisateurs connectés et concernés (middleware d'authentification), ou passer "
                        "par une messagerie interne",
                    refs=["RGPD art. 5.1.c", "RGPD art. 25", "RGPD art. 32"], confidence=0.8))
                break  # un constat par route
    return out


# ---------------------------------------------------------------- envoi à une API tierce
HTTP_CALL = re.compile(
    r"\b(?:axios(?:\.(?:get|post|put|patch|request))?|fetch|got(?:\.(?:get|post))?|superagent\.(?:get|post)|request\.(?:get|post)"
    r"|requests\.(?:get|post|put|patch)|httpx\.(?:get|post|put|patch)|Http::(?:get|post)|curl_init)\s*\(")
PERSONAL_ARG = re.compile(
    r"\b(?:\w+\.)?(email|e_mail|courriel|telephone|t[ée]l[ée]phone|phone|adresse|address|date_?naissance|birth_?date"
    r"|nom|prenom|first_?name|last_?name|full_?name|num_secu|iban)\b(?!\s*\()", re.I)
LOCAL_URL = re.compile(r"""^\s*(?:["'`]\s*(?:/|\.|https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0))|[A-Z_]*(?:API|URL)?\s*\+\s*["'`]/|API\b)""")
SAFE_HOST = re.compile(r"(?:googleapis\.com/oauth|recaptcha|hcaptcha|stripe\.com|paypal\.com|sendgrid|mailgun|mailjet|brevo|sendinblue|postmarkapp|smtp)", re.I)


def run_third_party_api(files, ctx):
    out = []
    for rel in files:
        if is_test(rel) or re.search(r"(^|/)(public|static|assets|client|frontend|src/components)/", rel):
            continue  # code navigateur : appels vers sa propre API
        text = ctx.read(rel)
        lines = text.split("\n")
        for m in HTTP_CALL.finditer(text):
            raw = text[m.end():m.end() + 300]
            if LOCAL_URL.match(raw) or SAFE_HOST.search(raw):
                continue
            # cible externe : URL https absolue ou variable d'environnement / de configuration
            if not re.match(r"""\s*(?:["'`]https?://|process\.env\.|os\.environ|os\.getenv|config\.|settings\.|env\()""", raw):
                continue
            args = strip_strings(raw.split(";")[0].split("\n\n")[0])
            pers = PERSONAL_ARG.search(args)
            if not pers:
                continue
            n = line_of(text, m.start())
            out.append(Finding(
                axis="rgpd", check_id="rgpd.donnees_vers_tiers", severity="majeure",
                file=rel, line=n, evidence=lines[n - 1].strip(),
                problem=f"Une donnée personnelle (`{pers.group(1)}`) est envoyée à un service externe : sous-traitance "
                        "non encadrée (contrat art. 28, transfert hors UE possible), à mentionner dans la politique de "
                        "confidentialité",
                fix="Vérifier que le prestataire est sous contrat de sous-traitance et hébergé dans l'UE (ou couvert par "
                    "une décision d'adéquation), n'envoyer que le minimum (ex. ville plutôt qu'adresse complète), mettre "
                    "les résultats en cache et citer ce destinataire dans la politique de confidentialité",
                refs=["RGPD art. 28", "RGPD art. 44", "RGPD art. 5.1.c"], confidence=0.65))
    return out


# ---------------------------------------------------------------- fichiers de données personnelles commités
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})\b")
FAKE_DOMAIN = re.compile(r"(?:^|\.)(?:example\.(?:com|org|net|fr)|example|test|invalid|localhost|local|exemple\.(?:com|fr)|domain\.com"
                         r"|domaine\.fr|email\.com|mail\.com|foo\.\w+|bar\.\w+|acme\.\w+|users\.noreply\.github\.com|sentry\.io)$", re.I)
PHONE_FR = re.compile(r"(?<![\d.])(?:\+33\s?|0)[1-9](?:[ .-]?\d{2}){4}(?![\d.])")
DATA_EXT = re.compile(r"\.(csv|tsv|ndjson|jsonl|sql|log|bak|dump)$", re.I)
# un .json n'est un export de personnes que si son nom le dit
DATA_JSON = re.compile(r"(users?|utilisateurs?|clients?|customers?|contacts?|membres?|members?|export|dump|backup|leads?|subscribers?"
                       r"|abonn[ée]s?|inscrits?|personnes?|employees?|salari[ée]s?|patients?|[ée]l[èe]ves?|students?|adherents?)[^/]*\.json$", re.I)
NOT_DATA = re.compile(r"(^|/)(seeds?|seeders?|i18n|locales?|lang|translations?|samples?|demo)(/|$)|(seed|sample|demo|example|fake|dummy|mock)[^/]*$", re.I)
DB_EXT = re.compile(r"\.(db|sqlite3?|mdb|accdb|dump|bak)$", re.I)
PHOTO_DIR = re.compile(r"(?:^|/)(avatars?|uploads?|photos?|profil(?:e)?s?|portraits?|users?|membres?|identit\w*|justificatifs?|cni|documents?)/[^/]+\.(?:png|jpe?g|webp|heic|gif|pdf)$", re.I)
SKIP = re.compile(r"(^|/)(package(-lock)?\.json|composer\.(json|lock)|yarn\.lock|pnpm-lock\.yaml|tsconfig.*\.json|\.github/|docker-compose)", re.I)


def run_committed(files, ctx):
    out = []
    photos = []
    for f in ctx.inventory.get("files", []):
        rel = f["path"]
        if is_test(rel) or SKIP.search(rel):
            continue
        if PHOTO_DIR.search(rel):
            photos.append(rel)
            continue
        if f.get("binary") and DB_EXT.search(rel):
            out.append(Finding(
                axis="rgpd", check_id="rgpd.fichier_donnees_commite", severity="critique",
                file=rel, line=None, evidence="",
                problem="Une base de données ou une sauvegarde est versionnée dans le dépôt : toutes les données qu'elle "
                        "contient (comptes, e-mails, hash de mots de passe) sont copiées chez chaque personne qui clone",
                fix=f"Supprimer le fichier (`git rm --cached {rel}`), l'ajouter au .gitignore, purger l'historique "
                    "(git filter-repo) et fournir à la place un script de création avec des données fictives",
                refs=["RGPD art. 32", "RGPD art. 5.1.f", "CWE-538"], confidence=0.85))
            continue
        if f.get("binary") or not (DATA_EXT.search(rel) or DATA_JSON.search(rel)) or NOT_DATA.search(rel) \
                or f.get("size", 0) > 20_000_000:
            continue
        text = ctx.read(rel)
        emails = [m for m in EMAIL.finditer(text) if not FAKE_DOMAIN.search(m.group(1))
                  and not re.search(r"(noreply|no-reply|contact|support|admin|info|webmaster|postmaster|abuse|dpo|rgpd|privacy)@", m.group(0), re.I)]
        phones = list(PHONE_FR.finditer(text))
        rows = {line_of(text, m.start()) for m in emails} | {line_of(text, p.start()) for p in phones}
        if len(rows) < 5:
            continue  # pas un fichier d'enregistrements
        first = min([m.start() for m in emails] + [p.start() for p in phones])
        n = line_of(text, first)
        nb = len({m.group(0).lower() for m in emails})
        out.append(Finding(
            axis="rgpd", check_id="rgpd.fichier_donnees_commite", severity="critique",
            file=rel, line=n, evidence=text.split("\n")[n - 1].strip(),
            problem=f"Fichier de données versionné contenant des coordonnées réelles ({nb} adresses e-mail, "
                    f"{len(phones)} numéros de téléphone) : fuite de données personnelles vers quiconque accède au dépôt",
            fix=f"Retirer `{rel}` du dépôt et de l'historique (git filter-repo), l'ajouter au .gitignore et le remplacer "
                "par un jeu de données fictif (domaines `example.com`, numéros factices)",
            refs=["RGPD art. 32", "RGPD art. 5.1.f", "RGPD art. 33"], confidence=0.8))
    if photos:
        folder = photos[0].rsplit("/", 1)[0]
        out.append(Finding(
            axis="rgpd", check_id="rgpd.fichier_donnees_commite", severity="majeure",
            file=photos[0], line=None, evidence="",
            problem=f"{len(photos)} photo(s) ou document(s) d'utilisateurs versionné(s) dans `{folder}/` : l'image d'une "
                    "personne est une donnée personnelle, elle ne doit pas vivre dans le code source",
            fix=f"Retirer `{folder}/` du dépôt (git rm --cached + .gitignore), stocker les fichiers envoyés par les "
                "utilisateurs hors du dépôt (dossier de données ou stockage objet) et utiliser des avatars génériques "
                "pour la démo",
            refs=["RGPD art. 5.1.f", "RGPD art. 32"], confidence=0.7))
    return out


CHECKS = [
    Check(id="rgpd.exposition_donnees", axis="rgpd", kind="static", applies_to=JS,
          params={"priorite": 1}, run=run_exposure, refs=["RGPD art. 5.1.c"]),
    Check(id="rgpd.donnees_vers_tiers", axis="rgpd", kind="static", applies_to=JS + ["*.py", "*.php"],
          params={"priorite": 2}, run=run_third_party_api, refs=["RGPD art. 28"]),
    Check(id="rgpd.fichier_donnees_commite", axis="rgpd", kind="static", applies_to=["*"],
          params={"priorite": 1}, run=run_committed, refs=["RGPD art. 32"]),
]
