# Fonts

`inter-rj.woff2` is the one face of the report (CSS family `"Inter RJ"`, declared in `frontend/tokens.css`).
It is embedded into `index.html` as a data URI, so the browser, the Cytoscape canvas and any Python label
measurement all use the same glyph widths.

| | |
|---|---|
| Face | Inter 4.1, variable (`InterVariable.ttf` from the release zip), by The Inter Project Authors |
| Source | https://github.com/rsms/inter/releases/download/v4.1/Inter-4.1.zip (GitHub release `v4.1`, 2024-11-16) |
| Zip SHA-256 | `9883fdd4a49d4fb66bd8177ba6625ef9a64aa45899767dde3d36aa425756b11e` |
| Licence | SIL Open Font License 1.1, `OFL.txt` (the release's `LICENSE.txt`, unchanged). No Reserved Font Name. |
| Axes kept | `wght` 400–700 (default 400); `opsz` pinned at 14 (text size) |
| Characters | U+0020–007E, U+00A0–00FF, U+0100–017F (Latin Extended-A, for names), Δ, thin and narrow no-break spaces, non-breaking hyphen, – — ‘ ’ “ ” • …, ← ↑ → ↓, − ≈ ≤ ≥, ✓ |
| ✕ | U+2715 is not in Inter; the subset maps it to Inter's × glyph (U+00D7), so "✕N" rule-break labels stay in this face |
| OpenType features | `kern`, `tnum` (`font-variant-numeric: tabular-nums` works). Dropped: `calt` (it turns `->` into an arrow), `liga`, the `cv`/`ss` sets, hinting |
| Size | 26,600 bytes (budget 40 KB), SHA-256 `0c3d4fc396a0baec4bab5020e41cc62f75734cd7511ab1cd6ccf67d91cebe121` |

Why Inter: it was drawn for screen UI at 11–16 px. Its tall x-height keeps 12 px meta text and 15 px station labels
readable on a projector, its digits are open and distinct (3/8, 1/7), it has tabular figures, and it covers
→ ← ≈ ≤ ≥ − × without falling back to a second face.

## Rebuild

fontTools 4.69.1 + brotli 1.2.1, run outside the repo on the unzipped release (deterministic: same bytes every run).

```bash
uvx --from 'fonttools[woff]' python -I make_subset.py InterVariable.ttf inter-rj.woff2
```

```python
# make_subset.py
import io, sys
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

src, out = sys.argv[1], sys.argv[2]
font = instantiateVariableFont(TTFont(src, recalcTimestamp=False), {"opsz": 14, "wght": (400, 700)})
buf = io.BytesIO(); font.save(buf); buf.seek(0); font = TTFont(buf, recalcTimestamp=False)  # re-read after instancing
ranges = [(0x20, 0x7E), (0xA0, 0xFF), (0x100, 0x17F)]
extra = [0x394, 0x2009, 0x2011, 0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2022, 0x2026, 0x202F,
         0x2190, 0x2191, 0x2192, 0x2193, 0x2212, 0x2248, 0x2264, 0x2265, 0x2713]
opts = subset.Options()
opts.layout_features = ["kern", "tnum"]
opts.name_IDs = [0, 1, 2, 3, 4, 5, 6, 13, 14]   # keeps copyright + licence fields inside the font
opts.hinting = False
opts.notdef_outline = True
sub = subset.Subsetter(opts)
sub.populate(unicodes=[c for a, b in ranges for c in range(a, b + 1)] + extra)
sub.subset(font)
for t in font["cmap"].tables:                     # U+2715 -> the multiplication sign glyph
    if t.isUnicode():
        t.cmap[0x2715] = t.cmap[0xD7]
font.flavor = "woff2"
font.save(out)
```
