"""Generates frontend/js/tokens.js from frontend/tokens.css (the single source) for Cytoscape, which cannot read CSS
variables. Run after editing tokens.css:

    uv run python scripts/gen_tokens.py
"""
import json
import re
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
TOKENS_CSS = FRONTEND / "tokens.css"
TOKENS_JS = FRONTEND / "js" / "tokens.js"   # bundled by render.py as the first APP_FILES entry

# CSS name prefix -> TOKENS key for non-colour values. Colours (any name) go to TOKENS.color, --line-<n> to TOKENS.line.
GROUPS = {"map": "map", "font": "font", "fs": "fontSize", "lh": "lineHeight", "fw": "fontWeight", "tracking": "tracking",
          "measure": "measure", "space": "space", "radius": "radius", "dur": "duration", "ease": "ease", "focus": "focus",
          "shadow": "shadow", "scrollbar": "scrollbar"}
COLOUR = re.compile(r"#[0-9a-f]{6}|transparent|rgba?\([^)]*\)")
REDUCED = re.compile(r"@media\s*\(prefers-reduced-motion:\s*reduce\)\s*\{\s*:root\s*\{([^}]*)\}\s*\}")
JS_HEADER = """/* GENERATED from frontend/tokens.css by `uv run python scripts/gen_tokens.py`; do not edit.
   Classic script: the global TOKENS is for Cytoscape styles, which cannot read CSS variables. Draw canvas labels
   after the face has loaded, e.g. document.fonts.load(TOKENS.fontWeight.station + ' ' + TOKENS.fontSize.station
   + 'px ' + TOKENS.font.face).then(...). TOKENS.reducedMotion holds the prefers-reduced-motion overrides. */
"""


def _decls(block: str) -> dict[str, str]:
    out = {}
    for name, value in re.findall(r"--([a-z0-9-]+)\s*:\s*([^;]+);", block):
        assert name not in out, f"--{name} defined twice in tokens.css"
        out[name] = " ".join(value.split())
    return out


def css_vars(css: str) -> tuple[dict[str, str], dict[str, str]]:
    """(custom properties of :root, the prefers-reduced-motion overrides), comments stripped, values as written."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    reduced = REDUCED.search(css)
    root = "".join(re.findall(r":root\s*\{([^}]*)\}", REDUCED.sub("", css)))
    return _decls(root), _decls(reduced.group(1)) if reduced else {}


def resolve(value: str, env: dict[str, str]) -> str:
    for _ in range(10):
        value, n = re.subn(r"var\(--([a-z0-9-]+)\)", lambda m: env[m.group(1)], value)
        if not n:
            return value
    raise AssertionError(f"var() nesting too deep in {value!r}")


def js_value(value: str):
    if m := re.fullmatch(r"(-?\d+(?:\.\d+)?)(px|ms)?", value):
        num = float(m.group(1))
        return int(num) if num.is_integer() else num
    if re.fullmatch(r"\d+(?: \d+)+", value):
        return [int(x) for x in value.split()]
    return value


def _camel(name: str) -> str:
    head, *rest = name.split("-")
    return head + "".join(p[:1].upper() + p[1:] for p in rest)


def to_tokens(decls: dict[str, str], env: dict[str, str]) -> dict:
    tokens: dict = {}
    lines = {}
    for name, raw in decls.items():
        value = resolve(raw, env)
        if m := re.fullmatch(r"line-(\d+)", name):
            lines[int(m.group(1))] = value
        elif COLOUR.fullmatch(value):
            tokens.setdefault("color", {})[_camel(name)] = value
        else:
            prefix, _, rest = name.partition("-")
            assert prefix in GROUPS and rest, f"--{name}: unknown token group (add its prefix to GROUPS)"
            tokens.setdefault(GROUPS[prefix], {})[_camel(rest)] = js_value(value)
    if lines:
        assert sorted(lines) == list(range(1, len(lines) + 1)), f"--line-N must run 1..N without gaps: {sorted(lines)}"
        tokens["line"] = [lines[i] for i in sorted(lines)]
    return tokens


def load_tokens(css: str | None = None) -> dict:
    root, reduced = css_vars(TOKENS_CSS.read_text() if css is None else css)
    tokens = to_tokens(root, root)
    if reduced:
        tokens["reducedMotion"] = to_tokens(reduced, {**root, **reduced})
    return tokens


def render_js(tokens: dict) -> str:
    return JS_HEADER + "var TOKENS = " + json.dumps(tokens, indent=2, ensure_ascii=False) + ";\n"


if __name__ == "__main__":
    TOKENS_JS.write_text(render_js(load_tokens()))
    print(f"wrote {TOKENS_JS}")
