"""Information et droits des personnes : politique de confidentialité absente, aucun moyen de supprimer son compte.
RGPD art. 12-13 (information), art. 17 (effacement), art. 5.1.e (durée de conservation) ; LCEN art. 6."""
from __future__ import annotations

import re

from core.contracts import Check, Finding
from checks.rgpd._common import (PAGE_FILES, PRIVACY_FILE, PRIVACY_TEXT, RETENTION_TEXT, all_paths, is_test,
                                 page_paths, scan, text_paths)

# Champ de formulaire qui collecte une donnée personnelle
PERSONAL_INPUT = re.compile(
    r"""<input\b[^>]*\btype\s*=\s*["']?(?:email|tel|password)\b[^>]*>"""
    r"""|<(?:input|textarea|select)\b[^>]*\bname\s*=\s*["'](?:e?mail|email_?address|courriel|t[ée]l[ée]phone|telephone|phone(?:_?number)?|tel"""
    r"""|nom|prenom|pr[ée]nom|first_?name|last_?name|full_?name|adresse|address|date_?(?:de_?)?naissance|birth_?date|dob)["'][^>]*>""",
    re.I)


def _privacy_present(ctx) -> bool:
    """Une page ou un lien de politique de confidentialité / mentions légales existe-t-il quelque part ?"""
    for rel in all_paths(ctx):
        name = rel.rsplit("/", 1)[-1]
        if PRIVACY_FILE.search(name) and not is_test(rel):
            return True
    for rel in page_paths(ctx):
        if PRIVACY_TEXT.search(ctx.read(rel)):
            return True
    return False


def run_policy(files, ctx):
    files = [f for f in files if not is_test(f)]
    first = next(iter(scan(ctx, files, PERSONAL_INPUT)), None)
    if first is None or _privacy_present(ctx):
        return []
    rel, n, text, _, _ = first
    return [Finding(
        axis="rgpd", check_id="rgpd.information_absente", severity="majeure",
        file=rel, line=n, evidence=text,
        problem="Le site collecte des données personnelles (e-mail, téléphone, identité…) mais ne contient ni politique "
                "de confidentialité ni mentions légales : les personnes ne sont pas informées de la finalité, de la "
                "durée de conservation ni de leurs droits",
        fix="Ajouter une page « Données personnelles » liée depuis chaque formulaire et le pied de page : responsable "
            "du traitement, finalité, base légale, destinataires, durée de conservation, droits (accès, rectification, "
            "effacement) et contact ; ajouter une phrase d'information sous le formulaire",
        refs=["RGPD art. 12", "RGPD art. 13", "LCEN art. 6"], confidence=0.85)]


# Table qui contient des personnes : SQL (CREATE TABLE), Prisma (model), Mongoose (Schema), Django/SQLAlchemy (class Model)
PERSON_TABLE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`\"\[]?(\w+)[`\"\]]?\s*\((?P<sql>[^;]*?)\)\s*(?:;|`|\"|'|$)"
    r"|\bmodel\s+(\w+)\s*\{(?P<prisma>[^}]*)\}"
    r"|\b(\w+)\s*=\s*new\s+(?:mongoose\.)?Schema\s*\(\s*\{(?P<mongo>.{0,1500}?)\}\s*[,)]"
    r"|\bclass\s+(\w+)\s*\([^)]*(?:Model|Base|AbstractUser|AbstractBaseUser)[^)]*\)\s*:(?P<py>(?:\n[ \t]+[^\n]*){1,40})",
    re.I | re.S | re.M)
EMAIL_COL = re.compile(r"\b(?:e_?mail|email_?address|courriel)\b", re.I)
DELETE_ROUTE = re.compile(
    r"""\.delete\s*\(\s*["'`]|methods\s*=\s*\[[^\]]*["']DELETE|@(?:app|router|bp)\.delete\s*\(|@DeleteMapping|\bdef\s+(?:delete|destroy|supprimer)\w*\s*\("""
    r"""|["'`/](?:(?:supprimer|suppression|delete|close|remove)[-_]?(?:mon[-_]?|my[-_]?)?(?:compte|account|profil|profile|me|user)|desinscription|d[ée]sinscrire|unsubscribe)["'`/]""",
    re.I)


def _deletes(table: str, corpus: str) -> bool:
    t = re.escape(table)
    singular = re.escape(table[:-1]) if table.lower().endswith("s") else t
    return bool(re.search(
        rf"DELETE\s+FROM\s+[`\"\[]?{t}\b"                                          # SQL
        rf"|\b(?:{t}|{singular})\w*\.(?:destroy|deleteOne|deleteMany|findByIdAndDelete|findOneAndDelete|findByIdAndRemove"
        rf"|remove|delete)\s*\("                                                    # Sequelize / Mongoose / Prisma
        rf"|\.{t}\.(?:delete|deleteMany)\s*\(|\b{singular}\.objects\.[^\n]*\.delete\s*\(",  # prisma.user / Django
        corpus, re.I))


def run_erasure(files, ctx):
    files = [f for f in text_paths(ctx, max_size=500_000) if not is_test(f)
             and re.search(r"\.(js|mjs|cjs|ts|py|php|rb|java|kt|go|cs|sql|prisma)$", f)]
    tables = []
    for rel in files:
        text = ctx.read(rel)
        for m in PERSON_TABLE.finditer(text):
            body = next(g for g in (m.group("sql"), m.group("prisma"), m.group("mongo"), m.group("py")) if g is not None)
            name = next(g for g in (m.group(1), m.group(3), m.group(5), m.group(7)) if g)
            if EMAIL_COL.search(body) and not re.search(r"(log|audit|newsletter_?archive|history)", name, re.I):
                n = text.count("\n", 0, m.start()) + 1
                tables.append((rel, n, text.split("\n")[n - 1].strip(), name))
    if not tables:
        return []
    corpus = "\n".join(ctx.read(f) for f in files)
    if DELETE_ROUTE.search(corpus):
        return []  # une route de suppression existe : on ne sait pas l'attribuer sans exécuter, on ne signale rien
    if any(RETENTION_TEXT.search(ctx.read(p)) for p in page_paths(ctx) + [p for p in text_paths(ctx) if p.lower().endswith(".md")]):
        return []  # politique de conservation / d'effacement documentée
    out = []
    for rel, n, text, name in tables:
        if _deletes(name, corpus):
            continue
        out.append(Finding(
            axis="rgpd", check_id="rgpd.effacement_impossible", severity="majeure",
            file=rel, line=n, evidence=text,
            problem=f"La table `{name}` stocke des personnes (e-mail…) mais aucun code ne permet de supprimer un compte "
                    "ni de purger les données, et aucune durée de conservation n'est documentée : droit à l'effacement "
                    "et limitation de la conservation non respectés",
            fix=f"Ajouter une route authentifiée de suppression de compte (`DELETE FROM {name} WHERE id = ?` et les "
                "données liées, ou anonymisation) et une purge planifiée des comptes inactifs ; documenter la durée "
                "de conservation dans la politique de confidentialité",
            refs=["RGPD art. 17", "RGPD art. 5.1.e"], confidence=0.75))
    return out


CHECKS = [
    Check(id="rgpd.information_absente", axis="rgpd", kind="static", applies_to=PAGE_FILES,
          params={"priorite": 1}, run=run_policy, refs=["RGPD art. 13"]),
    Check(id="rgpd.effacement_impossible", axis="rgpd", kind="static", applies_to=["*"],
          params={"priorite": 2}, run=run_erasure, refs=["RGPD art. 17"]),
]
