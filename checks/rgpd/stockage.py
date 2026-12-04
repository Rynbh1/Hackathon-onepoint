"""Stockage et traitement de données : mot de passe envoyé par e-mail, données dans le stockage du navigateur,
outils de monitoring qui captent des données personnelles, données bancaires et données sensibles (art. 9).
RGPD art. 5.1.c, 5.1.f, 9, 32, 35 ; PCI-DSS 3.2 ; CWE-312, CWE-922."""
from __future__ import annotations

import re

from core.contracts import Check, Finding
from checks.rgpd._common import CODE_FILES, PAGE_FILES, is_test, line_of, scan, strip_strings

JS = ["*.js", "*.mjs", "*.cjs", "*.ts", "*.jsx", "*.tsx", "*.vue", "*.svelte", "*.html", "*.htm", "*.ejs", "*.astro"]
SCHEMA_FILES = CODE_FILES + ["*.sql", "*.prisma", "*.graphql", "*.gql"]


def _args(text: str, start: int, limit: int = 1500) -> str:
    depth, i, end = 1, start, min(len(text), start + limit)
    while i < end and depth:
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        i += 1
    return text[start:i]


# ---------------------------------------------------------------- 2. mot de passe envoyé par e-mail
MAIL_CALL = re.compile(
    r"\b(?:sendMail|sendEmail|send_mail|send_email|mail|wp_mail|mb_send_mail|EmailMessage|EmailMultiAlternatives|send_mass_mail"
    r"|(?:sgMail|mailer|transporter|transport|resend\.emails|mailgun\.messages|client\.messages|postmark\w*|Mail)\.(?:send\w*|create|to))\s*\(")
PWD_VAR = re.compile(r"\b(?!\w*(?:reset|link|lien|url|token|hash|forgot|oubli|policy|regle|rule|length|min|max|hint))"
                     r"\w*(?:password|passwd|mot_?de_?passe|motdepasse|mdp|pwd)\w*\b(?!\s*\()", re.I)
PWD_IN_TEXT = re.compile(r"(?:password|mot\s+de\s+passe|mdp)\s*:?\s*(?:<[^>]{0,20}>\s*)?(?:\$\{|\{\{|<%=|[\"'`]\s*\+\s*\w|\{\w)", re.I)


def run_mail_pwd(files, ctx):
    out = []
    for rel, n, text, m, full in scan(ctx, [f for f in files if not is_test(f)], MAIL_CALL):
        raw = _args(full, m.end())
        one = re.fullmatch(r"\s*(\w+)\s*\)?\s*", raw)
        if one:  # sendMail(options) : regarder l'objet options déclaré plus haut
            d = re.search(r"\b" + re.escape(one.group(1)) + r"\s*=\s*\{", full[:m.start()])
            raw = full[d.end():d.end() + 1500].split("};")[0] if d else raw
        if not (PWD_VAR.search(strip_strings(raw)) or PWD_IN_TEXT.search(raw)):
            continue
        out.append(Finding(
            axis="rgpd", check_id="rgpd.mdp_par_email", severity="critique",
            file=rel, line=n, evidence=text,
            problem="Un mot de passe est envoyé par e-mail : il transite et reste stocké en clair dans les boîtes de "
                    "réception, les serveurs de messagerie et les sauvegardes (la CNIL proscrit cette pratique)",
            fix="Ne jamais envoyer de mot de passe : envoyer un lien de définition / réinitialisation à usage unique, "
                "aléatoire (`crypto.randomBytes(32)`) et expirant en moins d'une heure",
            refs=["RGPD art. 32", "CNIL délibération 2022-100", "CWE-319"], confidence=0.8))
    return out


# ---------------------------------------------------------------- 3. données personnelles dans localStorage
STORAGE = re.compile(r"\b(?:localStorage|sessionStorage|window\.localStorage)\s*(?:\.setItem\s*\(|\[\s*[\"'`]\w+[\"'`]\s*\]\s*=(?!=)|\.(?!setItem|getItem|removeItem|clear|key|length)\w+\s*=(?!=))")
STORE_PERSONAL = re.compile(
    r"\b\w*(?:password|passwd|mot_?de_?passe|mdp|pwd|e_?mail|courriel|phone|telephone|adresse|address"
    r"|user|utilisateur|membre|profil|profile|customer|nom|prenom|first_?name|last_?name|birth_?date|naissance|iban|card_?num\w*)"
    r"(?:_?(?:data|info|infos|details|obj|object|json))?\b(?!\s*\()", re.I)


def run_storage(files, ctx):
    out = []
    for rel, n, text, m, full in scan(ctx, [f for f in files if not is_test(f)], STORAGE):
        seg = full[m.start():m.end() + 250].split("\n")[0] if not m.group(0).endswith("(") else "setItem(" + _args(full, m.end(), 400)
        seg = re.sub(r"\b(?:localStorage|sessionStorage|setItem)\b", "", seg)
        seg = re.sub(r"(?:\b\w+\s*\.\s*)+(\w+)", r"\1", seg)  # a.b.c -> c : seule la dernière propriété compte
        hit = STORE_PERSONAL.search(seg)
        if not hit:
            continue
        pwd = bool(re.search(r"pass|mot_?de|mdp|pwd|iban|card", hit.group(0), re.I))
        out.append(Finding(
            axis="rgpd", check_id="rgpd.stockage_navigateur", severity="critique" if pwd else "majeure",
            file=rel, line=n, evidence=text,
            problem=f"Donnée personnelle (`{hit.group(0)}`) écrite dans le stockage du navigateur : elle y reste en clair "
                    "sans expiration, lisible par tout script de la page (une XSS ou une extension suffit) et par "
                    "toute personne utilisant le même poste",
            fix="Garder ces données côté serveur et ne stocker au plus qu'un identifiant de session dans un cookie "
                "`HttpOnly; Secure; SameSite` ; si un cache local est indispensable, n'y mettre que le strict "
                "nécessaire et le vider à la déconnexion",
            refs=["RGPD art. 32", "RGPD art. 5.1.c", "CWE-922"], confidence=0.8))
    return out


# ---------------------------------------------------------------- 4. monitoring qui capte des données personnelles
MONITORING = [
    (re.compile(r"\bsendDefaultPii\s*[:=]\s*(?:true|True)\b|\bsend_default_pii\s*=\s*True\b"),
     "Sentry est configuré avec `sendDefaultPii` : adresses IP, cookies, en-têtes et utilisateurs connectés partent chez Sentry",
     "Passer `sendDefaultPii: false` et filtrer les données dans `beforeSend` ; vérifier la région UE de l'hébergement Sentry"),
    (re.compile(r"\bmask(?:All)?(?:Text|Inputs?|_all_inputs|_all_text)\s*[:=]\s*(?:false|False)\b|\bblockAllMedia\s*:\s*false\b"),
     "L'enregistrement de session (replay) est configuré sans masquage : tout ce que tape ou voit l'utilisateur "
     "(e-mails, adresses, messages) est envoyé à l'outil d'analyse",
     "Laisser le masquage par défaut (`maskAllText: true`, `maskAllInputs: true`) et ne démasquer que des éléments "
     "précis sans donnée personnelle"),
]
LOGROCKET = re.compile(r"\bLogRocket\.init\s*\(|\bFullStory\.init\s*\(|\bFS\.init\s*\(|\binit\s*\(\s*\{\s*orgId\b")
SANITIZE = re.compile(r"inputSanitizer|textSanitizer|requestSanitizer|responseSanitizer|fs-exclude|fs-mask|data-private|setConsent|consent", re.I)


def run_monitoring(files, ctx):
    out = []
    files = [f for f in files if not is_test(f)]
    for rx, problem, fix in MONITORING:
        for rel, n, text, _, _ in scan(ctx, files, rx):
            out.append(Finding(axis="rgpd", check_id="rgpd.monitoring_donnees", severity="majeure", file=rel, line=n,
                               evidence=text, problem=problem, fix=fix,
                               refs=["RGPD art. 5.1.c", "RGPD art. 28", "RGPD art. 44"], confidence=0.85))
    for rel, n, text, m, full in scan(ctx, files, LOGROCKET):
        if SANITIZE.search(full):
            continue
        out.append(Finding(
            axis="rgpd", check_id="rgpd.monitoring_donnees", severity="majeure", file=rel, line=n, evidence=text,
            problem="Un outil d'enregistrement de session (LogRocket / FullStory) est initialisé sans aucun masquage ni "
                    "recueil de consentement : chaque saisie et chaque requête réseau sont envoyées chez ce prestataire",
            fix="Configurer `dom.inputSanitizer` / `network.requestSanitizer` (ou les classes d'exclusion), et ne lancer "
                "l'outil qu'après consentement",
            refs=["RGPD art. 5.1.c", "RGPD art. 28", "Loi Informatique et Libertés art. 82"], confidence=0.7))
    return out


# ---------------------------------------------------------------- 5 et 8. colonnes de schéma : carte bancaire, données sensibles
def _schema_rx(names: str) -> re.Pattern:
    """Déclaration d'un champ persistant nommé `names` : SQL, Prisma, Mongoose, Sequelize, Django, SQLAlchemy, TypeORM, GraphQL."""
    n = rf"[`\"\[]?(?P<col>{names})[`\"\]]?"
    n1, n2, n3, n4 = (n.replace("<col>", f"<col{i}>") for i in range(1, 5))
    return re.compile(
        rf"(?:^|[\s(,])(?:{n1})\s+(?:TEXT|VARCHAR|CHAR|NVARCHAR|INTEGER|INT|BIGINT|NUMERIC|DECIMAL|BLOB|BYTEA|JSONB?|BOOLEAN|BOOL|DATE|String|Int|BigInt|Boolean|Json|Bytes|DateTime)\b"
        rf"|\b(?:{n2})\s*:\s*(?:\{{\s*type\s*:\s*)?(?:String|Number|Boolean|Date|DataTypes\.\w+|Sequelize\.\w+|Schema\.Types\.\w+|\[String\])\b(?!\s*\()"
        rf"|\b(?:{n3})\s*=\s*(?:models\.\w+Field|(?:db\.)?Column|mapped_column|fields\.\w+)\s*\("
        rf"|@Column\b[^\n]*\n\s*(?:{n4})\s*[!?]?:",
        re.I | re.M)


def _col(m) -> str:
    return next(v for k, v in m.groupdict().items() if k.startswith("col") and v)


CARD = _schema_rx(r"cvv2?|cvc2?|cryptogramme|card_?verification\w*|card_?security_?code|card_?number|card_?num|numero_?(?:de_?)?carte|num_?carte|cc_?number|ccnum|credit_?card(?:_?number)?|pan_?number")
SENSITIVE = {
    "santé": r"sante|donnees_?sante|health_?(?:data|record|info|condition|status|issue)s?|healthcare\w*|medical\w*|m[ée]dical\w*|maladie\w*|pathologie\w*|diagnostic_?m[ée]dical|traitement_?medical|handicap\w*|disabilit\w*|allergies?|groupe_?sanguin|blood_?type|pregnan\w*|grossesse",
    "religion ou convictions": r"religion\w*|confession|croyances?(?:_?religieuses?)?",
    "origine ethnique": r"ethni\w*|origine_?ethnique|race_?ethni\w*",
    "orientation sexuelle": r"orientation_?sexuelle|sexual_?orientation|orientation",
    "opinions politiques ou syndicales": r"opinion_?politique|political\w*|parti_?politique|syndicat\w*|union_?membership|trade_?union",
    "biométrie": r"biometri\w*|empreintes?_?(?:digitales?|biom[ée]triques?)|face_?(?:encoding|template)s?",
    "numéro de sécurité sociale": r"nir|num_?secu\w*|numero_?secu\w*|securite_?sociale|social_?security\w*|ssn",
}
SENSITIVE_RX = {k: _schema_rx(v) for k, v in SENSITIVE.items()}
SENSITIVE_INPUT = re.compile(r"""<(?:input|select|textarea)\b[^>]*\bname\s*=\s*["'](?P<col>""" + "|".join(SENSITIVE.values()) + r""")["']""", re.I)


def run_card(files, ctx):
    out, seen = [], set()
    for rel, n, text, m, _ in scan(ctx, [f for f in files if not is_test(f)], CARD):
        if rel in seen:
            continue  # un constat par fichier
        seen.add(rel)
        col = _col(m)
        cvv = bool(re.match(r"cv|crypto|card_?(?:verif|secu)", col, re.I))
        out.append(Finding(
            axis="rgpd", check_id="rgpd.donnees_bancaires", severity="critique",
            file=rel, line=n, evidence=text,
            problem=(f"Le cryptogramme de carte (`{col}`) est stocké : c'est interdit après autorisation du paiement "
                     "(PCI-DSS 3.2) et sa fuite permet de payer à la place du titulaire" if cvv else
                     f"Le numéro de carte bancaire (`{col}`) est stocké par l'application : donnée à risque de fraude "
                     "qui impose le chiffrement et la conformité PCI-DSS"),
            fix="Ne jamais stocker de données de carte : déléguer le paiement à un prestataire (Stripe, Adyen, PayPal…) "
                "et ne conserver que son jeton de paiement et les 4 derniers chiffres",
            refs=["RGPD art. 32", "PCI-DSS 3.2", "PCI-DSS 3.4", "CWE-312"], confidence=0.85))
    return out


def run_sensitive(files, ctx):
    out, seen = [], set()
    files = [f for f in files if not is_test(f)]
    for label, rx in SENSITIVE_RX.items():
        for rel, n, text, m, full in scan(ctx, files, rx):
            col = _col(m)
            if label == "orientation sexuelle" and col.lower() == "orientation" \
                    and not re.search(r"sex|genre|gender|lgbt|attirance", full, re.I):
                continue  # « orientation » seul : souvent une orientation d'écran ou de bâtiment
            if (rel, n) in seen:
                continue
            seen.add((rel, n))
            out.append(_sensitive(rel, n, text, label, col))
    for rel, n, text, m, _ in scan(ctx, [f for f in files if re.search(r"\.(html?|ejs|hbs|pug|njk|twig|php|vue|svelte|jsx|tsx|erb|jinja2?|j2)$", f)], SENSITIVE_INPUT):
        col = m.group("col")
        if col.lower() == "orientation" or (rel, n) in seen:
            continue
        seen.add((rel, n))
        label = next(k for k, v in SENSITIVE.items() if re.fullmatch(v, col, re.I))
        out.append(_sensitive(rel, n, text, label, col))
    return out


def _sensitive(rel, n, text, label, col):
    nir = label.startswith("numéro")
    return Finding(
        axis="rgpd", check_id="rgpd.donnees_sensibles", severity="majeure",
        file=rel, line=n, evidence=text,
        problem=(f"Le champ `{col}` collecte le numéro de sécurité sociale (NIR) : son usage est strictement encadré "
                 "(décret-cadre) et réservé à certains organismes" if nir else
                 f"Le champ `{col}` collecte une donnée sensible ({label}) : son traitement est interdit sauf exception "
                 "(consentement explicite…), il exige une analyse d'impact (AIPD) et un chiffrement"),
        fix=("Vérifier que l'organisme est autorisé à traiter le NIR ; sinon le supprimer et utiliser un identifiant "
             "interne. S'il est nécessaire : chiffrement au repos, accès restreint et journalisé" if nir else
             "Vérifier que la donnée est indispensable (sinon la supprimer) ; si elle l'est : consentement explicite "
             "distinct, chiffrement de la colonne, accès restreint et journalisé, AIPD, hébergeur HDS pour la santé"),
        refs=["RGPD art. 9", "RGPD art. 35", "RGPD art. 32"] if not nir else ["RGPD art. 87", "RGPD art. 32"],
        confidence=0.75)


CHECKS = [
    Check(id="rgpd.mdp_par_email", axis="rgpd", kind="static", applies_to=CODE_FILES,
          params={"priorite": 1}, run=run_mail_pwd, refs=["RGPD art. 32"]),
    Check(id="rgpd.stockage_navigateur", axis="rgpd", kind="static", applies_to=JS,
          params={"priorite": 1}, run=run_storage, refs=["CWE-922"]),
    Check(id="rgpd.monitoring_donnees", axis="rgpd", kind="static", applies_to=CODE_FILES + PAGE_FILES,
          params={"priorite": 2}, run=run_monitoring, refs=["RGPD art. 28"]),
    Check(id="rgpd.donnees_bancaires", axis="rgpd", kind="static", applies_to=SCHEMA_FILES,
          params={"priorite": 1}, run=run_card, refs=["PCI-DSS 3.2"]),
    Check(id="rgpd.donnees_sensibles", axis="rgpd", kind="static", applies_to=SCHEMA_FILES + PAGE_FILES,
          params={"priorite": 2}, run=run_sensitive, refs=["RGPD art. 9"]),
]
