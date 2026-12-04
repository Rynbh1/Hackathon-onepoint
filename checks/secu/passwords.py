"""Mots de passe et jetons : hash faible (MD5/SHA1), clair, aléa non cryptographique. CWE-916/256/338."""
from __future__ import annotations

import re

from core.contracts import Check, Finding
from checks.secu._common import JS_FILES, is_test, scan

WEAK_HASH = re.compile(r"""createHash\(\s*["'](md5|sha1|sha-1|sha256)["']\s*\)|\b(md5|sha1)\s*\(""", re.I)
PWD_CTX = re.compile(r"(password|passwd|mot_?de_?passe|motdepasse|\bmdp\b|\bpwd\b|\bpass\b|hacher|hash_?password)", re.I)


def run_hash(files, ctx):
    out = []
    for rel, n, text, m, full in scan(ctx, [f for f in files if not is_test(f)], WEAK_HASH):
        algo = (m.group(1) or m.group(2)).lower()
        lines = full.split("\n")
        window = "\n".join(lines[max(0, n - 6):n + 3])
        pwd = bool(PWD_CTX.search(window))
        if algo == "sha256" and not pwd:
            continue  # sha256 pour un ETag ou une empreinte : légitime
        out.append(Finding(
            axis="securite", check_id="secu.hash_faible", severity="critique" if pwd else "majeure",
            file=rel, line=n, evidence=text,
            problem=(f"Mots de passe hachés en {algo.upper()} sans sel : cassables en quelques secondes (tables arc-en-ciel, GPU)"
                     if pwd else f"Algorithme de hachage {algo.upper()} obsolète"),
            fix="Utiliser bcrypt (`await bcrypt.hash(mdp, 12)` / `bcrypt.compare`) ou argon2id ; migrer les hash existants à la prochaine connexion",
            refs=["CWE-916", "CWE-328", "OWASP A02"], confidence=0.95 if pwd else 0.6))
    return out


# mot_de_passe = ? avec req.body.mdp en paramètre direct, ou comparaison === avec req.body
PLAIN_CMP = re.compile(r"""(password|mot_?de_?passe|motdepasse|mdp|pwd)\w*\s*(?:===?|!==?)\s*req\.body\.\w+|req\.body\.(password|mdp|motDePasse|mot_de_passe|pwd)\s*(?:===?|!==?)""", re.I)
PLAIN_INSERT = re.compile(r"""(?:INSERT|UPDATE)[^;]*(?:password|mot_de_passe|mdp)[^;]*\[[^\]]*req\.body\.(?:password|mdp|motDePasse|mot_de_passe|pwd)\b""", re.I | re.S)


def run_plain(files, ctx):
    out, seen = [], set()
    for rx in (PLAIN_CMP, PLAIN_INSERT):
        for rel, n, text, _, _ in scan(ctx, [f for f in files if not is_test(f)], rx):
            if (rel, n) in seen:
                continue
            seen.add((rel, n))
            out.append(Finding(
                axis="securite", check_id="secu.mdp_clair", severity="critique",
                file=rel, line=n, evidence=text,
                problem="Mot de passe stocké ou comparé en clair : une fuite de la base expose directement les comptes",
                fix="Stocker `await bcrypt.hash(mdp, 12)` et vérifier avec `await bcrypt.compare(mdp, hash)`",
                refs=["CWE-256", "OWASP A02"], confidence=0.85))
    return out


RANDOM = re.compile(r"Math\.random\s*\(\s*\)")
TOKEN_CTX = re.compile(r"(token|jeton|secret|password|mot_?de_?passe|mdp|reset|reinit|otp|code|session|cle|key|salt|nonce)", re.I)


def run_random(files, ctx):
    out = []
    for rel, n, text, _, full in scan(ctx, [f for f in files if not is_test(f)], RANDOM):
        lines = full.split("\n")
        window = "\n".join(lines[max(0, n - 3):n + 1])
        if not TOKEN_CTX.search(window):
            continue
        out.append(Finding(
            axis="securite", check_id="secu.alea_faible", severity="majeure",
            file=rel, line=n, evidence=text,
            problem="Jeton de sécurité généré avec Math.random() : valeur prédictible, un attaquant peut deviner le jeton (réinitialisation de mot de passe…)",
            fix="Utiliser `crypto.randomBytes(32).toString('hex')` ou `crypto.randomUUID()`, et stocker le jeton haché avec une expiration",
            refs=["CWE-338", "OWASP A02"], confidence=0.85))
    return out


CHECKS = [
    Check(id="secu.hash_faible", axis="securite", kind="static", applies_to=JS_FILES + ["*.py", "*.php"], params={"priorite": 1}, run=run_hash, refs=["CWE-916"]),
    Check(id="secu.mdp_clair", axis="securite", kind="static", applies_to=JS_FILES, params={"priorite": 1}, run=run_plain, refs=["CWE-256"]),
    Check(id="secu.alea_faible", axis="securite", kind="static", applies_to=JS_FILES, params={"priorite": 2}, run=run_random, refs=["CWE-338"]),
]
