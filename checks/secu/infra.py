"""Docker, CI GitHub Actions et TLS désactivé (CWE-250, CWE-295, CWE-94, OWASP A05/A02/A08)."""
from __future__ import annotations

import re
from pathlib import PurePosixPath

from core.contracts import Check, Finding
from checks.secu._common import JS_FILES, PHP_FILES, PY_FILES, is_test, scan


def _f(cid, sev, rel, n, text, problem, fix, refs, conf=0.9):
    return Finding(axis="securite", check_id=cid, severity=sev, file=rel, line=n, evidence=text,
                   problem=problem, fix=fix, refs=refs, confidence=conf)


def _is_dockerfile(p):
    name = PurePosixPath(p).name.lower()
    return name == "dockerfile" or name.startswith("dockerfile.") or name.endswith(".dockerfile")


def run_docker(files, ctx):
    out = []
    for f in ctx.inventory["files"]:
        rel = f["path"]
        if f["binary"] or not _is_dockerfile(rel):
            continue
        lines = ctx.read(rel).split("\n")
        users = [(i, l) for i, l in enumerate(lines, 1) if re.match(r"\s*USER\s+", l, re.I)]
        froms = [(i, l) for i, l in enumerate(lines, 1) if re.match(r"\s*FROM\s+", l, re.I)]
        last_from = froms[-1][0] if froms else 0
        final_users = [(i, l) for i, l in users if i > last_from]
        if froms and (not final_users or re.match(r"\s*USER\s+(root|0)\b", final_users[-1][1], re.I)):
            i, l = final_users[-1] if final_users else froms[-1]
            out.append(_f("secu.docker", "majeure", rel, i, l.strip(),
                          "Le conteneur tourne en root : une faille dans l'application donne les droits root dans le conteneur",
                          "Ajouter avant le CMD : `USER node` (image Node) ou créer un utilisateur (`RUN adduser -D app` puis `USER app`)",
                          ["CWE-250", "OWASP A05"]))
        for i, l in enumerate(lines, 1):
            s = l.strip()
            if re.match(r"(COPY|ADD)\s+.*(^|\s|/)\.env(\s|$)", s, re.I):
                out.append(_f("secu.docker", "critique", rel, i, s,
                              "Le fichier .env est copié dans l'image : ses secrets sont lisibles par quiconque récupère l'image",
                              "Ne pas copier .env (ajouter `.env` au .dockerignore) ; passer les secrets à l'exécution (`docker run --env-file`, secrets Docker)",
                              ["CWE-538", "OWASP A05"]))
            elif re.match(r"(ENV|ARG)\s+\w*(SECRET|PASSWORD|PASSWD|TOKEN|API_?KEY|PRIVATE)\w*[\s=]+\S+", s, re.I) and "$" not in s.split(None, 2)[-1][:2]:
                out.append(_f("secu.docker", "critique", rel, i, s,
                              "Secret écrit en clair dans le Dockerfile : il reste dans chaque couche de l'image",
                              "Injecter le secret à l'exécution (variables d'environnement, secrets Docker/BuildKit `--mount=type=secret`)",
                              ["CWE-798", "OWASP A07"], 0.85))
            elif re.match(r"FROM\s+[^\s:@]+(:latest)?(\s|$)", s, re.I) and not re.match(r"FROM\s+(scratch|\$)", s, re.I) and "@sha256" not in s:
                out.append(_f("secu.docker", "mineure", rel, i, s,
                              "Image de base sans version figée (:latest implicite) : builds non reproductibles, mises à jour non maîtrisées",
                              "Figer la version : `FROM node:20-alpine` (idéalement avec son digest @sha256)",
                              ["CWE-1357", "OWASP A06"], 0.8))
    return out


GHA_INJECT = re.compile(r"\$\{\{\s*github\.(?:event\.(?:issue|pull_request|comment|review|review_comment|discussion|pages|commits|head_commit)[\w.\[\]*]*\.(?:title|body|name|message|label|ref|email)|head_ref)\s*\}\}")
GHA_PRT = re.compile(r"^\s*pull_request_target\s*:", re.M)


def run_ci(files, ctx):
    out = []
    for rel in files:
        text = ctx.read(rel)
        lines = text.split("\n")
        in_run = False
        for i, l in enumerate(lines, 1):
            if re.match(r"\s*-?\s*run\s*:", l):
                in_run = True
            elif re.match(r"\s*-?\s*(uses|with|name|env)\s*:", l):
                in_run = False
            if in_run and GHA_INJECT.search(l):
                out.append(_f("secu.ci", "critique", rel, i, l.strip(),
                              "Donnée contrôlée par un tiers (titre d'issue/PR, branche…) injectée dans un script `run:` : exécution de commandes dans la CI et vol des secrets",
                              "Passer la valeur par une variable d'environnement (`env: TITRE: ${{ github.event.issue.title }}`) et utiliser \"$TITRE\" dans le script",
                              ["CWE-94", "OWASP A08"], 0.9))
        if GHA_PRT.search(text) and re.search(r"ref\s*:\s*\$\{\{\s*github\.event\.pull_request\.head\.(sha|ref)", text):
            n = text.count("\n", 0, GHA_PRT.search(text).start()) + 1
            out.append(_f("secu.ci", "critique", rel, n, lines[n - 1].strip(),
                          "pull_request_target avec checkout du code de la PR : le code d'un fork s'exécute avec les secrets du dépôt",
                          "Utiliser `pull_request` pour builder le code des forks, ou ne pas checkout `head.sha` dans un workflow pull_request_target",
                          ["CWE-829", "OWASP A08"], 0.9))
    return out


TLS_OFF = re.compile(
    r"rejectUnauthorized\s*:\s*false|NODE_TLS_REJECT_UNAUTHORIZED\s*[=:]\s*[\"']?0|strictSSL\s*:\s*false"
    r"|verify\s*=\s*False|ssl\._create_unverified_context|CERT_NONE|check_hostname\s*=\s*False"
    r"|CURLOPT_SSL_VERIFY(?:PEER|HOST)\s*,\s*(?:false|0)|InsecureSkipVerify\s*:\s*true")


def run_tls(files, ctx):
    return [_f("secu.tls_desactive", "majeure", rel, n, text,
               "Vérification des certificats TLS désactivée : un attaquant sur le réseau peut intercepter et modifier les échanges (man-in-the-middle)",
               "Supprimer l'option et garder la vérification par défaut ; pour un certificat interne, fournir son autorité (`ca:` / `verify='/chemin/ca.pem'`)",
               ["CWE-295", "OWASP A02"], 0.9)
            for rel, n, text, _, _ in scan(ctx, [f for f in files if not is_test(f)], TLS_OFF)]


CHECKS = [
    Check(id="secu.docker", axis="securite", kind="static", applies_to=["*"], run=run_docker, params={"priorite": 2}, refs=["CWE-250"]),
    Check(id="secu.ci", axis="securite", kind="static", applies_to=[".github/workflows/*.yml", ".github/workflows/*.yaml"], run=run_ci, params={"priorite": 2}, refs=["CWE-94"]),
    Check(id="secu.tls_desactive", axis="securite", kind="static", applies_to=JS_FILES + PY_FILES + PHP_FILES + ["*.go", "*.env", "*.yml", "*.yaml", "Dockerfile"], run=run_tls, params={"priorite": 2}, refs=["CWE-295"]),
]
