"""Traceurs et ressources tierces chargés sans consentement. Loi Informatique et Libertés art. 82, directive ePrivacy art. 5.3, RGPD art. 6 et 44."""
from __future__ import annotations

import re

from core.contracts import Check, Finding
from checks.rgpd._common import PAGE_FILES, is_test, scan, text_paths

# Traceurs publicitaires / de mesure d'audience soumis à consentement (liste CNIL des traceurs non exemptés)
TRACKERS = {
    "Google Analytics / Tag Manager": r"googletagmanager\.com|google-analytics\.com|\bgtag\s*\(\s*['\"]config|\bga\s*\(\s*['\"]create|['\"]G-[A-Z0-9]{6,}['\"]|['\"]UA-\d{4,}-\d+['\"]|['\"]GTM-[A-Z0-9]{4,}['\"]",
    "Meta (Facebook) Pixel": r"connect\.facebook\.net|\bfbq\s*\(\s*['\"]init",
    "Hotjar": r"static\.hotjar\.com|\bhjid\s*:",
    "Microsoft Clarity": r"clarity\.ms",
    "LinkedIn Insight": r"snap\.licdn\.com|_linkedin_partner_id",
    "TikTok Pixel": r"analytics\.tiktok\.com|\bttq\.load\s*\(",
    "Twitter/X Pixel": r"static\.ads-twitter\.com|\btwq\s*\(\s*['\"]init",
    "Mixpanel": r"cdn\.mxpnl\.com|mixpanel\.init\s*\(",
    "Segment": r"cdn\.segment\.com|analytics\.load\s*\(\s*['\"]",
    "Yandex Metrica": r"mc\.yandex\.ru",
    "Google Ads / DoubleClick": r"googleadservices\.com|doubleclick\.net|googlesyndication\.com",
}
TRACKER_RX = re.compile("|".join(f"(?P<t{i}>{rx})" for i, rx in enumerate(TRACKERS.values())))
TRACKER_NAMES = list(TRACKERS)
TRACKER_FILES = PAGE_FILES + ["*.js", "*.mjs", "*.ts"]

# Gestionnaire de consentement (CMP) ou mécanisme maison
CONSENT = re.compile(
    r"tarteaucitron|cookieconsent|cookie-consent|axeptio|didomi|onetrust|cookiebot|klaro|orejime|usercentrics|iubenda"
    r"|quantcast|consentmanager|complianz|cookieyes|termly|gtag\s*\(\s*['\"]consent|\bconsent(?:ement)?\s*[=:(]"
    r"|hasConsent|getConsent|consentGiven|accept(?:er)?_?cookies|cookies?_?accept|bandeau[-_]?cookies?|cookie[-_]?banner", re.I)


def _has_consent(ctx) -> bool:
    for rel in text_paths(ctx, max_size=500_000):
        if re.search(r"\.(js|mjs|ts|jsx|tsx|vue|svelte|html?|ejs|hbs|pug|njk|twig|php|py|json|erb)$", rel) \
                and CONSENT.search(ctx.read(rel)):
            return True
    return False


def run_trackers(files, ctx):
    hits = [h for h in scan(ctx, [f for f in files if not is_test(f) and not f.endswith(".min.js")], TRACKER_RX)]
    if not hits or _has_consent(ctx):
        return []
    out, seen = [], set()
    for rel, n, text, m, _ in hits:
        name = TRACKER_NAMES[int(m.lastgroup[1:])]
        if (rel, name) in seen:
            continue
        seen.add((rel, name))
        out.append(Finding(
            axis="rgpd", check_id="rgpd.traceur_sans_consentement", severity="majeure",
            file=rel, line=n, evidence=text,
            problem=f"{name} est chargé dès l'arrivée sur la page alors qu'aucun recueil de consentement n'existe "
                    "dans le projet : dépôt de traceurs illégal (sanctions CNIL régulières)",
            fix="Ne charger le script qu'après un consentement explicite via une CMP (tarteaucitron.js, Axeptio, Didomi…), "
                "avec un bouton « Refuser » aussi visible que « Accepter », ou passer à une mesure d'audience exemptée "
                "(Matomo configuré selon la CNIL)",
            refs=["Loi Informatique et Libertés art. 82", "ePrivacy art. 5.3", "Lignes directrices CNIL cookies 2020"],
            confidence=0.9))
    return out


# Ressources chargées depuis un domaine tiers : l'adresse IP du visiteur lui est transmise
EXTERNAL = re.compile(r"""<(?:script|link|iframe|img)\b[^>]*?\b(?:src|href)\s*=\s*["'](https?:)?//([^/"'\s>]+)[^"']*["']""", re.I)
CSS_IMPORT = re.compile(r"""@import\s+(?:url\()?\s*["']?(https?:)?//([^/"'\s)]+)""", re.I)
FONTS = re.compile(r"fonts\.(?:googleapis|gstatic)\.com|use\.typekit\.net|fonts\.bunny", re.I)
CDN = re.compile(r"(?:^|\.)(?:unpkg\.com|jsdelivr\.net|cdnjs\.cloudflare\.com|code\.jquery\.com|ajax\.googleapis\.com|stackpath\.bootstrapcdn\.com"
                 r"|maxcdn\.bootstrapcdn\.com|cdn\.tailwindcss\.com|kit\.fontawesome\.com|cdn\.skypack\.dev|esm\.sh|ka-f\.fontawesome\.com)$", re.I)
EMBED = re.compile(r"(?:^|\.)(?:youtube\.com|youtube-nocookie\.com|vimeo\.com|player\.vimeo\.com|maps\.google\.\w+|google\.com|twitter\.com|x\.com|instagram\.com|facebook\.com)$", re.I)


def run_third_party(files, ctx):
    out, seen = [], set()
    files = [f for f in files if not is_test(f)]
    for rx in (EXTERNAL, CSS_IMPORT):
        for rel, n, text, m, _ in scan(ctx, files, rx):
            host = m.group(2).lower().split(":")[0]
            tag = m.group(0)[:8].lower()
            if FONTS.search(host):
                kind, sev, conf = "police Google Fonts / Typekit", "majeure", 0.85
            elif tag.startswith("<iframe") and EMBED.search(host):
                kind, sev, conf = "intégration (vidéo, carte, réseau social)", "majeure", 0.8
            elif CDN.search(host):
                kind, sev, conf = "bibliothèque sur un CDN public", "mineure", 0.7
            else:
                continue
            key = "fonts" if FONTS.search(host) else host
            if key in seen:
                continue  # un constat par domaine (et un seul pour les polices) suffit
            seen.add(key)
            out.append(Finding(
                axis="rgpd", check_id="rgpd.ressource_tierce", severity=sev,
                file=rel, line=n, evidence=text,
                problem=f"{kind[0].upper() + kind[1:]} chargée depuis `{host}` : l'adresse IP de chaque visiteur est "
                        "transmise à ce tiers, souvent hors UE, sans information ni consentement"
                        + (" (Google Fonts : LG München, 20 janv. 2022)" if "police" in kind else ""),
                fix="Héberger la ressource sur le serveur du site (`npm install` puis servir depuis /public, ou "
                    "google-webfonts-helper pour les polices) ; pour une vidéo ou une carte, afficher une vignette "
                    "et ne charger l'iframe qu'après un clic (consentement)",
                refs=["RGPD art. 6", "RGPD art. 44", "Loi Informatique et Libertés art. 82"], confidence=conf))
    return out


SAVE_UNINIT = re.compile(r"saveUninitialized\s*:\s*true")


def run_session(files, ctx):
    out = []
    for rel, n, text, _, _ in scan(ctx, [f for f in files if not is_test(f)], SAVE_UNINIT):
        out.append(Finding(
            axis="rgpd", check_id="rgpd.cookie_avant_consentement", severity="mineure",
            file=rel, line=n, evidence=text,
            problem="`saveUninitialized: true` dépose un cookie de session à tout visiteur, même anonyme et avant toute "
                    "action : traceur non nécessaire déposé sans consentement",
            fix="Passer `saveUninitialized: false` : le cookie n'est créé qu'à la connexion (recommandé par la "
                "documentation d'express-session pour respecter les lois sur les cookies)",
            refs=["Loi Informatique et Libertés art. 82", "ePrivacy art. 5.3"], confidence=0.75))
    return out


CHECKS = [
    Check(id="rgpd.traceur_sans_consentement", axis="rgpd", kind="static", applies_to=TRACKER_FILES,
          params={"priorite": 1}, run=run_trackers, refs=["Loi Informatique et Libertés art. 82"]),
    Check(id="rgpd.ressource_tierce", axis="rgpd", kind="static", applies_to=PAGE_FILES + ["*.css", "*.scss"],
          params={"priorite": 2}, run=run_third_party, refs=["RGPD art. 44"]),
    Check(id="rgpd.cookie_avant_consentement", axis="rgpd", kind="static", applies_to=["*.js", "*.mjs", "*.cjs", "*.ts"],
          params={"priorite": 2}, run=run_session, refs=["ePrivacy art. 5.3"]),
]
