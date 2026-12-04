"""Outils partagés des checks du chemin B (a11y + green). Préfixe "_" : ignoré par le registre."""
from __future__ import annotations

import re
import warnings

from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning

from core.contracts import FINDINGS_SCHEMA, SEVERITIES, Finding

warnings.filterwarnings("ignore", category=MarkupResemblesLocatorWarning)

HTML_FILES = ["*.html", "*.htm", "*.ejs", "*.hbs", "*.njk", "*.php", "*.vue"]
JSX_FILES = ["*.jsx", "*.tsx"]
CSS_FILES = ["*.css", "*.scss", "*.less"]
CODE_FILES = ["*.js", "*.mjs", "*.cjs", "*.ts", "*.jsx", "*.tsx"]


def lines_of(ctx, rel: str) -> list[str]:
    return ctx.read(rel).split("\n")


def line_text(lines: list[str], n: int | None) -> str:
    if not n or n < 1 or n > len(lines):
        return ""
    return lines[n - 1].strip()


def line_at(text: str, offset: int) -> int:
    """Numéro de ligne (1-based) d'un offset dans le texte."""
    return text.count("\n", 0, offset) + 1


def parse_html(ctx, rel: str):
    """(soup, lignes). html.parser conserve tag.sourceline (1-based)."""
    text = ctx.read(rel)
    return BeautifulSoup(text, "html.parser"), text.split("\n")


# ---------------------------------------------------------------- notes 1 à 5
#
# importance : faut-il corriger vite ? 5 = bloquant / urgent, 1 = cosmétique.
# effort     : temps + complexité de la correction. S = < 30 min, simple ; M = une demi-journée,
#              plusieurs fichiers ; L = plusieurs jours ou refonte.
# correction : faut-il s'atteler tôt à la correction ? Part de l'importance, puis
#              +1 si l'effort est L (long chantier : à démarrer tôt pour finir à temps),
#              -1 si l'effort est S et l'importance <= 2 (petit correctif peu urgent : peut attendre).
# La sévérité borne l'importance : critique 4-5, majeure 3-4, mineure 1-2.
# Surcharge possible par check dans config.yaml : params: {importance: 3, effort: M}.
NOTES = {
    # a11y
    "a11y.img_alt": (4, "S"), "a11y.alt_pertinence": (2, "S"), "a11y.form_label": (4, "S"),
    "a11y.headings": (2, "S"), "a11y.lang": (3, "S"), "a11y.title": (3, "S"), "a11y.duplicate_id": (2, "S"),
    "a11y.click_non_interactive": (4, "M"), "a11y.tabindex_positive": (2, "S"), "a11y.zoom": (4, "S"),
    "a11y.empty_name": (4, "S"), "a11y.generic_link": (2, "S"), "a11y.media_autoplay": (3, "S"),
    "a11y.iframe_title": (3, "S"), "a11y.focus_outline": (4, "S"), "a11y.contrast": (4, "M"),
    # green
    "green.image_weight": (3, "S"), "green.image_format": (2, "S"), "green.video_autoplay": (3, "S"),
    "green.lazy_loading": (2, "S"), "green.web_fonts": (2, "M"), "green.font_format": (1, "S"),
    "green.blocking_scripts": (2, "S"), "green.dist_committed": (3, "M"), "green.source_maps": (2, "S"),
    "green.minification": (1, "S"), "green.heavy_deps": (3, "L"), "green.polling": (4, "M"),
    "green.unthrottled_events": (2, "M"), "green.nginx_compression": (3, "S"), "green.nginx_cache": (3, "S"),
    "green.requetes": (3, "M"),
}
# l'importance reste cohérente avec la sévérité du barème commun
SEVERITY_BAND = {"critique": (4, 5), "majeure": (3, 4), "mineure": (1, 2)}
EFFORT_LABEL = {"S": "rapide et simple, moins de 30 min", "M": "modérée, environ une demi-journée",
                "L": "longue ou complexe, plusieurs jours"}


def notes(check, severity: str, importance: int | None = None, effort: str | None = None) -> tuple[int, str, int]:
    """(importance, effort, note de correction), toutes deux sur 5."""
    low, high = SEVERITY_BAND[severity]
    imp0, eff0 = NOTES.get(check.id, (high, "M"))
    imp = max(low, min(high, int(importance or check.params.get("importance") or imp0)))
    eff = effort or check.params.get("effort") or eff0
    fix = imp + (1 if eff == "L" else -1 if eff == "S" and imp <= 2 else 0)
    return imp, eff, max(1, min(5, fix))


TAG = re.compile(r"`[^`]*`|(<[/!%]?[a-zA-Z%][^<>\n]{0,80}>)")


def code_tags(text: str) -> str:
    """Met les balises citées (<h4>, <img src=…>, <%= x %>) entre backticks : sinon le rendu
    Markdown les interprète comme du vrai HTML et casse la mise en page du rapport."""
    return TAG.sub(lambda m: f"`{m.group(1)}`" if m.group(1) else m.group(0), text)


def mk(check, file: str, line: int | None, lines: list[str] | None, severity: str, problem: str,
       fix: str, confidence: float = 1.0, evidence: str | None = None, source: str = "static",
       importance: int | None = None, effort: str | None = None) -> Finding:
    """Construit un Finding dont l'evidence est le texte exact de la ligne citée, notes 1-5 incluses."""
    if evidence is None:
        evidence = line_text(lines or [], line)
    imp, eff, fix_note = notes(check, severity, importance, effort)
    problem = f"{code_tags(problem).rstrip('. ')} — importance {imp}/5"
    fix = f"{code_tags(fix).rstrip('. ')} — correction {fix_note}/5 : {EFFORT_LABEL[eff]}"
    return Finding(axis=check.axis, check_id=check.id, severity=severity, file=file, line=line,
                   evidence=evidence, problem=problem, fix=fix, refs=list(check.refs),
                   confidence=confidence, source=source)


def has_html_root(soup) -> bool:
    return soup.find("html") is not None


# ---------------------------------------------------------------- LLM (checks à pré-filtre)

def number(lines: list[str], only: set[int] | None = None) -> str:
    return "\n".join(f"{i}: {l}" for i, l in enumerate(lines, 1) if only is None or i in only)


def ask_findings(check, ctx, rel: str, prompt: str) -> list[Finding]:
    """Appel LLM d'un check à pré-filtre, avec le routage et la cascade du moteur (chemin A).

    Même logique que llm.run_llm_check, mais avec notre prompt réduit : modèle choisi par
    llm.route() selon le mode, puis en hybride escalade vers Claude si llm.doubt() trouve la
    réponse du 4B peu crédible. Les evidence sont recalées sur le texte réel du fichier.
    """
    import llm  # import tardif : le module ne fait rien à l'import

    lines = lines_of(ctx, rel)
    model = llm.route(check, len(lines), len(prompt), ctx)

    def call(m: str) -> list:
        answer = ctx.ask(prompt, model=m, schema=FINDINGS_SCHEMA, files=[rel], task_id=check.id)
        return answer.get("findings", []) if isinstance(answer, dict) else []

    items, reason = [], ""
    try:
        items = call(model)
        if ctx.mode == "hybride" and not llm.is_claude(model):
            reason = llm.doubt(items, lines, ctx.config["limits"]["confidence_min"])
    except llm.LLMError:  # déjà tracé dans events.jsonl par llm.ask
        if ctx.mode != "hybride" or llm.is_claude(model):
            return []
        reason = "échec du 4B"
    if reason:
        cloud = check.model if check.model and llm.is_claude(check.model) else ctx.config["models"]["cloud"]
        ctx.emit(ctx.run_id, "cascade", check.id, model=cloud, file=rel, reason=reason)
        try:
            items, model = call(cloud), cloud
        except llm.LLMError:
            pass  # on garde la réponse du 4B : le vérificateur (chemin D) tranchera
    source = "claude" if llm.is_claude(model) else "local"

    out = []
    for item in items:
        try:
            n = int(item["line"])
            quoted = llm.NUM_PREFIX.sub("", str(item.get("evidence", ""))).strip()
            sev = item.get("severity") if item.get("severity") in SEVERITIES else "mineure"
            # preuve : l'extrait cité doit être sur la ligne indiquée (± 3), sinon on jette
            hit = None
            for cand in [n] + [n + d for d in (-1, 1, -2, 2, -3, 3)]:
                text = lines[cand - 1].strip() if 1 <= cand <= len(lines) else ""
                if quoted and text and (quoted in text or text in quoted):
                    hit = cand
                    break
            if hit is None:
                continue
            out.append(mk(check, rel, hit, lines, sev, str(item["problem"]), str(item["fix"]),
                          confidence=float(item.get("confidence", 0.5)), source=source))
        except (KeyError, TypeError, ValueError):
            continue
    return out
