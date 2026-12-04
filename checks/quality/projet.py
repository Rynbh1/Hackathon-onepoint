"""Hygiène du projet Node (package.json) : tests, linter, version de Node, dépendances."""
from __future__ import annotations

import json
import re

from core.contracts import Check, Finding

# Bibliothèques officiellement dépréciées ou en mode maintenance, et leur remplaçant.
DEPRECATED = {
    "moment": ("est en mode maintenance depuis 2020 (lourde, objets mutables)",
               "Remplacer par `Intl.DateTimeFormat` natif, `date-fns` ou `dayjs`"),
    "request": ("est dépréciée depuis 2020", "Utiliser `fetch` natif (Node 18+) ou `undici`"),
    "request-promise": ("est dépréciée avec `request`", "Utiliser `fetch` natif (Node 18+)"),
    "node-sass": ("est dépréciée", "Passer à `sass` (Dart Sass)"),
    "tslint": ("est dépréciée", "Passer à `eslint` avec `typescript-eslint`"),
    "istanbul": ("est abandonnée", "Passer à `c8` ou `nyc`"),
    "querystring": ("est dépréciée", "Utiliser `URLSearchParams`"),
    "crypto-js": ("n'est plus maintenue", "Utiliser le module natif `node:crypto` ou Web Crypto"),
}
LINTERS = ("eslint", "@biomejs/biome", "standard", "xo", "prettier", "oxlint", "jshint")
LINT_FILES = re.compile(r"(^|/)(\.eslintrc(\.\w+)?|eslint\.config\.[cm]?[jt]s|biome\.jsonc?|\.prettierrc(\.\w+)?|\.jshintrc)$")
TEST_FILES = re.compile(r"\.(test|spec)\.[cm]?[jt]sx?$|(^|/)(tests?|__tests__|spec)/.*\.[cm]?[jt]sx?$")
DEFAULT_TEST = "no test specified"


def _root_pkgs(files):
    """package.json racine et des sous-projets (hors node_modules, déjà exclus par l'inventaire)."""
    return [f for f in files if f == "package.json" or f.endswith("/package.json")]


def _load(ctx, rel):
    text = ctx.read(rel)
    try:
        return text, text.split("\n"), json.loads(text)
    except ValueError:
        return text, text.split("\n"), None


def _line(lines, key):
    """Ligne 1-based de la première clé JSON `"key"`, sinon 1."""
    rx = re.compile(r'^\s*"' + re.escape(key) + r'"\s*:')
    for i, l in enumerate(lines, 1):
        if rx.search(l):
            return i
    return 1


def _f(check, rel, lines, n, sev, problem, fix, conf, refs=()):
    return Finding(axis="qualite", check_id=check, severity=sev, file=rel, line=n,
                   evidence=lines[n - 1].strip(), problem=problem, fix=fix, refs=list(refs), confidence=conf)


def _all_paths(ctx):
    return [f["path"] for f in ctx.inventory.get("files", [])]


def run_tests(files, ctx):
    out = []
    paths = _all_paths(ctx)
    for rel in _root_pkgs(files):
        _, lines, pkg = _load(ctx, rel)
        if pkg is None:
            continue
        base = rel[: -len("package.json")]
        has_files = any(p.startswith(base) and TEST_FILES.search(p[len(base):]) for p in paths)
        script = (pkg.get("scripts") or {}).get("test", "")
        if has_files or (script and DEFAULT_TEST not in script):
            continue
        key = "scripts" if "scripts" in pkg else "name"
        out.append(_f("quality.tests_absents", rel, lines, _line(lines, key), "majeure",
                      "Aucun test automatisé (ni fichier de test, ni script `npm test`) : chaque modification peut casser "
                      "une fonctionnalité sans que personne ne le voie",
                      "Ajouter des tests (ex. `tests/trajets.test.js` avec `node:test` et `supertest`) et le script "
                      "`\"test\": \"node --test tests/\"`",
                      0.9))
    return out


def run_linter(files, ctx):
    out = []
    paths = _all_paths(ctx)
    for rel in _root_pkgs(files):
        _, lines, pkg = _load(ctx, rel)
        if pkg is None:
            continue
        deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
        scripts = pkg.get("scripts") or {}
        if any(d in deps for d in LINTERS) or "lint" in scripts or "eslintConfig" in pkg:
            continue
        if any(LINT_FILES.search(p) for p in paths):
            continue
        key = "scripts" if "scripts" in pkg else "name"
        out.append(_f("quality.linter_absent", rel, lines, _line(lines, key), "mineure",
                      "Aucun linter ni formateur configuré : style incohérent et erreurs simples (variables inutilisées, "
                      "`==`, promesses oubliées) non détectées",
                      "`npm i -D eslint` puis `npx eslint --init`, et ajouter le script `\"lint\": \"eslint .\"`",
                      0.9))
    return out


def run_engines(files, ctx):
    out = []
    for rel in _root_pkgs(files):
        _, lines, pkg = _load(ctx, rel)
        if pkg is None or "engines" in pkg or not pkg.get("dependencies"):
            continue
        out.append(_f("quality.engines_absent", rel, lines, _line(lines, "name"), "mineure",
                      "Version de Node non déclarée : l'application peut être lancée sur une version incompatible ou "
                      "plus maintenue",
                      "Ajouter `\"engines\": { \"node\": \">=20\" }` (et un fichier `.nvmrc`)",
                      0.85))
    return out


LOOSE_VER = re.compile(r"^\s*(\*|latest|x|>=?.*|.*\|\|.*|)\s*$", re.I)


def _deps(ctx, files):
    for rel in _root_pkgs(files):
        _, lines, pkg = _load(ctx, rel)
        if pkg is None:
            continue
        for section in ("dependencies", "devDependencies"):
            for name, ver in (pkg.get(section) or {}).items():
                if isinstance(ver, str):
                    yield rel, lines, name, ver, _line(lines, name)


def run_deprecated(files, ctx):
    out = []
    for rel, lines, name, ver, n in _deps(ctx, files):
        if name in DEPRECATED:
            why, fix = DEPRECATED[name]
            out.append(_f("quality.dependance_obsolete", rel, lines, n, "mineure",
                          f"La bibliothèque `{name}` {why} : plus d'évolutions ni de correctifs à attendre", fix, 0.95))
    return out


def run_loose_deps(files, ctx):
    out = []
    for rel, lines, name, ver, n in _deps(ctx, files):
        if LOOSE_VER.match(ver):
            out.append(_f("quality.dependance_non_figee", rel, lines, n, "majeure",
                          f"Version de `{name}` non bornée (`{ver or 'vide'}`) : la prochaine installation peut tirer "
                          "une version majeure incompatible ou compromise",
                          f"Fixer une version précise (`\"{name}\": \"x.y.z\"` ou `^x.y.z`) et commiter le package-lock.json",
                          0.95, ["OWASP A06"]))
    return out


CHECKS = [
    Check(id="quality.tests_absents", axis="qualite", kind="static", applies_to=["package.json"], run=run_tests),
    Check(id="quality.linter_absent", axis="qualite", kind="static", applies_to=["package.json"], run=run_linter),
    Check(id="quality.engines_absent", axis="qualite", kind="static", applies_to=["package.json"], run=run_engines),
    Check(id="quality.dependance_obsolete", axis="qualite", kind="static", applies_to=["package.json"],
          run=run_deprecated),
    Check(id="quality.dependance_non_figee", axis="qualite", kind="static", applies_to=["package.json"],
          run=run_loose_deps, refs=["OWASP A06"]),
]
