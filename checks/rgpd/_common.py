"""Outils partagés des checks RGPD (préfixe _ : ignoré par le registre)."""
from __future__ import annotations

import re

CODE_FILES = ["*.js", "*.mjs", "*.cjs", "*.ts", "*.jsx", "*.tsx", "*.py", "*.php", "*.rb", "*.java", "*.kt", "*.go", "*.cs"]
PAGE_FILES = ["*.html", "*.htm", "*.ejs", "*.hbs", "*.handlebars", "*.pug", "*.njk", "*.twig", "*.php",
              "*.vue", "*.svelte", "*.jsx", "*.tsx", "*.erb", "*.jinja", "*.jinja2", "*.j2", "*.cshtml", "*.astro"]
SQL_FILES = ["*.sql", "*.prisma"]

_TEST = re.compile(r"(^|/)(tests?|__tests__|spec|fixtures?|mocks?|__mocks__|e2e|cypress|examples?|samples?|docs?)/|\.(test|spec)\.\w+$", re.I)
_PAGE_EXT = re.compile(r"\.(html?|ejs|hbs|handlebars|pug|njk|twig|php|vue|svelte|jsx|tsx|erb|jinja2?|j2|cshtml|astro)$", re.I)


def is_test(path: str) -> bool:
    return bool(_TEST.search(path))


def all_paths(ctx) -> list[str]:
    return [f["path"] for f in ctx.inventory.get("files", [])]


def text_paths(ctx, max_size: int = 2_000_000) -> list[str]:
    return [f["path"] for f in ctx.inventory.get("files", []) if not f.get("binary") and f.get("size", 0) <= max_size]


def page_paths(ctx) -> list[str]:
    return [p for p in text_paths(ctx) if _PAGE_EXT.search(p) and not is_test(p)]


def scan(ctx, files, rx: re.Pattern):
    """(fichier, ligne 1-based, texte de la ligne, match, texte complet) pour chaque match."""
    for rel in files:
        text = ctx.read(rel)
        lines = text.split("\n")
        for m in rx.finditer(text):
            n = text.count("\n", 0, m.start()) + 1
            yield rel, n, lines[n - 1].strip(), m, text


def line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


_STR = re.compile(r"""`(?:\\.|[^`\\])*`|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'""")


def strip_strings(code: str) -> str:
    """Retire les littéraux de chaîne (garde les ${...} des gabarits JS), pour ne juger que les identifiants."""
    def keep_interp(m):
        s = m.group()
        if s.startswith("`"):
            return " ".join(re.findall(r"\$\{([^}]*)\}", s))
        if m.start() and code[m.start() - 1] in "fF":  # f-string Python
            return " ".join(re.findall(r"\{([^}]*)\}", s))
        return '""'
    return _STR.sub(keep_interp, code)


# Mentions d'information RGPD : politique de confidentialité, mentions légales, durée de conservation...
PRIVACY_TEXT = re.compile(
    r"politique\s+de\s+confidentialit|mentions?\s+l[ée]gales|donn[ée]es\s+(?:à\s+caract[èe]re\s+)?personnelles"
    r"|privacy\s+(?:policy|notice|statement)|\bRGPD\b|\bGDPR\b|protection\s+des\s+donn[ée]es|\bCNIL\b", re.I)
PRIVACY_FILE = re.compile(r"(confidentialit|privacy|mentions|rgpd|gdpr|legal|cgu|terms|donnees-personnelles|data-protection)", re.I)
RETENTION_TEXT = re.compile(
    r"dur[ée]e\s+de\s+conservation|conserv[ée]+s?\s+(?:pendant|durant|\d)|supprim[ée]+s?\s+(?:apr[èe]s|au\s+bout|automatiquement)"
    r"|data\s+retention|retention\s+period|deleted\s+after|droit\s+(?:à\s+l'|a\s+l')?effacement|right\s+to\s+(?:erasure|be\s+forgotten)", re.I)
