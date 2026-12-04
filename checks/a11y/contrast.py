"""Contraste texte / fond calculé depuis le CSS (RGAA 3.2, WCAG 1.4.3).

Couples pris dans une même règle (color + background). Si la règle n'a pas de fond,
on prend celui de body/html (défaut blanc) avec une confiance plus basse.
"""
import colorsys
import re

from core.contracts import Check

from checks.a11y._common import CSS_FILES, line_at, mk

COMMENT = re.compile(r"/\*.*?\*/", re.S)
RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
DECL = re.compile(r"(?:^|;)\s*([\w-]+)\s*:\s*([^;]+)")
VAR = re.compile(r"var\(\s*(--[\w-]+)\s*(?:,\s*([^)]+))?\)")
COLOR_TOKEN = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)|hsla?\([^)]*\)|\b[a-zA-Z]+\b")

NAMED = {
    "white": "#ffffff", "black": "#000000", "red": "#ff0000", "green": "#008000", "blue": "#0000ff",
    "gray": "#808080", "grey": "#808080", "silver": "#c0c0c0", "lightgray": "#d3d3d3", "lightgrey": "#d3d3d3",
    "darkgray": "#a9a9a9", "darkgrey": "#a9a9a9", "gainsboro": "#dcdcdc", "whitesmoke": "#f5f5f5",
    "yellow": "#ffff00", "orange": "#ffa500", "navy": "#000080", "maroon": "#800000", "purple": "#800080",
    "teal": "#008080", "olive": "#808000", "lime": "#00ff00", "aqua": "#00ffff", "cyan": "#00ffff",
    "fuchsia": "#ff00ff", "magenta": "#ff00ff", "beige": "#f5f5dc", "ivory": "#fffff0", "linen": "#faf0e6",
    "snow": "#fffafa", "wheat": "#f5deb3", "tan": "#d2b48c", "brown": "#a52a2a", "pink": "#ffc0cb",
    "gold": "#ffd700", "khaki": "#f0e68c", "lavender": "#e6e6fa", "lightyellow": "#ffffe0",
    "lightblue": "#add8e6", "lightgreen": "#90ee90", "lightpink": "#ffb6c1", "dimgray": "#696969",
    "dimgrey": "#696969", "darkblue": "#00008b", "darkred": "#8b0000", "darkgreen": "#006400",
    "coral": "#ff7f50", "salmon": "#fa8072", "tomato": "#ff6347", "skyblue": "#87ceeb", "plum": "#dda0dd",
}


def _num(s: str, scale: float) -> float:
    s = s.strip()
    return float(s[:-1]) * scale / 100 if s.endswith("%") else float(s)


def parse_color(value: str):
    """(r, g, b) en 0-255, ou None si couleur inconnue / transparente / non opaque."""
    for tok in COLOR_TOKEN.findall(value):
        t = tok.lower()
        if t.startswith("#"):
            h = t[1:]
            if len(h) in (3, 4):
                h = "".join(c * 2 for c in h)
            if len(h) == 8 and h[6:] != "ff":
                return None
            if len(h) not in (6, 8):
                continue
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        if t.startswith(("rgb", "hsl")):
            parts = [p for p in re.split(r"[\s,/]+", t[t.index("(") + 1:-1]) if p]
            if len(parts) < 3:
                return None
            if len(parts) > 3 and _num(parts[3], 1) < 1:
                return None
            try:
                if t.startswith("rgb"):
                    return tuple(round(_num(p, 255)) for p in parts[:3])
                hue = float(re.sub(r"deg$", "", parts[0])) / 360
                r, g, b = colorsys.hls_to_rgb(hue % 1, _num(parts[2], 1), _num(parts[1], 1))
                return (round(r * 255), round(g * 255), round(b * 255))
            except ValueError:
                return None
        if t in NAMED:
            return tuple(int(NAMED[t][i:i + 2], 16) for i in (1, 3, 5))
        if t in ("transparent", "inherit", "currentcolor", "initial", "unset"):
            return None
    return None


def _lum(rgb) -> float:
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(fg, bg) -> float:
    a, b = sorted((_lum(fg), _lum(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def _px(size: str):
    m = re.match(r"\s*([\d.]+)\s*(px|rem|em|pt)?", size or "")
    if not m:
        return None
    v, unit = float(m.group(1)), m.group(2) or "px"
    return v * {"px": 1, "rem": 16, "em": 16, "pt": 4 / 3}[unit]


def _large(sel: str, decls: dict) -> bool:
    px = _px(decls.get("font-size", ("", 0))[0]) if "font-size" in decls else None
    weight = decls.get("font-weight", ("", 0))[0].strip()
    bold = weight in ("bold", "bolder") or (weight.isdigit() and int(weight) >= 700)
    if px is None:
        return bool(re.search(r"(^|[\s,>+~])h[12]\b", sel))
    return px >= 24 or (bold and px >= 18.66)


def _rules(text: str):
    for m in RULE.finditer(text):
        decls = {}
        for d in DECL.finditer(m.group(2)):
            decls[d.group(1).lower()] = (d.group(2).strip(), m.start(2) + d.start(1))
        yield " ".join(m.group(1).split()), decls


def run(files, ctx):
    min_ratio = CHECK.params.get("min_ratio", 4.5)
    min_large = CHECK.params.get("min_ratio_large", 3.0)
    out = []
    for f in files:
        raw = ctx.read(f)
        text = COMMENT.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), raw)
        lines = raw.split("\n")
        rules = list(_rules(text))
        variables = {k: v[0] for _, d in rules for k, v in d.items() if k.startswith("--")}

        def resolve(v: str) -> str:
            for _ in range(5):
                if "var(" not in v:
                    break
                v = VAR.sub(lambda m: variables.get(m.group(1), m.group(2) or ""), v)
            return v

        def bg_of(decls):
            for key in ("background-color", "background"):
                if key in decls:
                    val = resolve(decls[key][0])
                    if "gradient" in val or "url(" in val:
                        return None, True  # fond image/dégradé : on ne conclut pas
                    return parse_color(val), True
            return None, False

        page_bg, page_fg = (255, 255, 255), (0, 0, 0)
        for sel, decls in rules:
            if re.fullmatch(r"(html|body|:root)(\s*,\s*(html|body|:root))*", sel):
                c, _ = bg_of(decls)
                page_bg = c or page_bg
                if "color" in decls:
                    page_fg = parse_color(resolve(decls["color"][0])) or page_fg

        for sel, decls in rules:
            if sel.startswith("@") or "::placeholder" in sel:
                continue
            bg, has_bg = bg_of(decls)
            if has_bg and bg is None:
                continue
            inherited_fg = False
            if "color" in decls:
                fg = parse_color(resolve(decls["color"][0]))
                pos = decls["color"][1]
            else:  # fond sans couleur de texte : le texte réel vient souvent d'enfants, on ne conclut pas
                continue
            if fg is None:
                continue
            inferred = not has_bg
            bg = bg or page_bg
            r = ratio(fg, bg)
            need = min_large if _large(sel, decls) else min_ratio
            if r >= need:
                continue
            if inferred and r < 1.5:
                continue  # texte invisible sur le fond de page : il est forcément posé sur un autre fond
            hexa = lambda c: "#%02x%02x%02x" % c
            out.append(mk(CHECK, f, line_at(text, pos), lines, "majeure",
                          f"Contraste {r:.2f}:1 pour « {sel[:60]} » ({hexa(fg)} sur {hexa(bg)}"
                          f"{', fond de la page supposé' if inferred else ''}) : minimum {need}:1",
                          f"Assombrir le texte ou éclaircir le fond pour atteindre {need}:1 (vérifier avec un outil de contraste)",
                          confidence=0.7 if (inferred or inherited_fg) else 0.9))
    return out


CHECK = Check(id="a11y.contrast", axis="a11y", kind="static", applies_to=CSS_FILES, run=run,
              params={"min_ratio": 4.5, "min_ratio_large": 3.0}, refs=["RGAA 3.2", "WCAG 1.4.3"])
