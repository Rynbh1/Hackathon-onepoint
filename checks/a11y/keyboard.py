"""Clavier : onclick sur un élément non interactif, tabindex positif (RGAA 7.1, 12.8)."""
import re

from core.contracts import Check

from checks.a11y._common import HTML_FILES, JSX_FILES, line_at, lines_of, mk, parse_html

NON_INTERACTIVE = ["div", "span", "li", "p", "img", "td", "tr", "i", "section", "article", "h1", "h2", "h3", "label"]
JSX_CLICK = re.compile(r"<(div|span|li|p|img|td|tr|i|section|article)\b([^>]*?)\bonClick\s*=", re.S)
TABINDEX = re.compile(r"\btab[iI]ndex\s*=\s*[\"'{]?\s*([1-9]\d*)")


def _keyboard_ok(attrs: dict) -> bool:
    role = attrs.get("role", "")
    has_key = any(k.lower() in ("onkeydown", "onkeyup", "onkeypress") for k in attrs)
    return role in ("button", "link", "checkbox", "tab", "menuitem") and "tabindex" in {k.lower() for k in attrs} and has_key


def run_click(files, ctx):
    out = []
    for f in files:
        if f.endswith((".jsx", ".tsx")):
            text = ctx.read(f)
            lines = text.split("\n")
            for m in JSX_CLICK.finditer(text):
                attrs = m.group(2)
                if "role=" in attrs and "tabIndex" in attrs and "onKey" in attrs:
                    continue
                out.append(mk(CLICK, f, line_at(text, m.start()), lines, "majeure",
                              f"<{m.group(1)}> cliquable (onClick) : ni focusable ni activable au clavier, ni annoncé comme bouton",
                              "Utiliser un <button type=\"button\"> (ou <a href> pour une navigation)", confidence=0.9))
            continue
        soup, lines = parse_html(ctx, f)
        for t in soup.find_all(NON_INTERACTIVE):
            if not any(k.lower() == "onclick" for k in t.attrs) or _keyboard_ok(t.attrs):
                continue
            label = t.get_text(strip=True)[:30]
            out.append(mk(CLICK, f, t.sourceline, lines, "majeure",
                          f"<{t.name}> cliquable{f' « {label} »' if label else ''} : inutilisable au clavier et non annoncé comme bouton",
                          "Remplacer par <button type=\"button\"> (garde le focus, Entrée/Espace et le rôle)"))
    return out


def run_tabindex(files, ctx):
    out = []
    for f in files:
        text = ctx.read(f)
        lines = text.split("\n")
        for m in TABINDEX.finditer(text):
            out.append(mk(TABIDX, f, line_at(text, m.start()), lines, "mineure",
                          f"tabindex={m.group(1)} : l'ordre de tabulation ne suit plus l'ordre de la page",
                          'Supprimer le tabindex positif (ou mettre tabindex="0") et ordonner le HTML'))
    return out


CLICK = Check(id="a11y.click_non_interactive", axis="a11y", kind="static", applies_to=HTML_FILES + JSX_FILES,
              run=run_click, refs=["RGAA 7.1", "WCAG 2.1.1", "WCAG 4.1.2"])
TABIDX = Check(id="a11y.tabindex_positive", axis="a11y", kind="static", applies_to=HTML_FILES + JSX_FILES,
               run=run_tabindex, refs=["RGAA 12.8", "WCAG 2.4.3"])
CHECKS = [CLICK, TABIDX]
