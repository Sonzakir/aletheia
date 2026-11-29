# judge-ux report (branch soner/feat-judge-ux)

## What I built
- **Judge home** (top of the Judge tab): the verdict on one line, a funnel strip "1,441 candidates → 518 survived the gates → 5 top findings", a "312 rejected → Appeals, with reasons" button that jumps to Appeals in one click, an LLM/token chip and the result hash.
- **Module map** (right column, inline SVG, no CDN): the declared modules folded into at most 9 boxes. server/x and client/x share one box. The boxes are the top-3 findings' modules, the most depended-on module (centre), the largest modules, and one "other" box. Rule-breaking links are dashed with a "✕ N" label (import lines that break the repo's own ArchUnit module rule), so the cue does not depend on colour. The top-3 findings are pinned on their boxes as numbered pins. Clicking a box expands it (members, LOC, locked modules, links).
- **Start here tour**: 5 fixed steps (largest module, most depended-on module, top finding, one locked decision, one appeal). Each step links to a file:line.
- **Traceability**: every file:line in the tour, cards, ranked table, decisions and appeals opens an in-app code panel. The panel highlights the cited lines (reusing `codeBlock`) and the module's box on the map. The GitHub permalink stays as a secondary link.
- **Snippets embedded at build time**: at most 60 citations, at most 40 lines each (about 69 KB for Artemis).
- **Empty and error states**: no findings, no view (old judge.json), missing sections and LLM off all render a note instead of crashing. Each section is built inside `renderSafely`.
- **Files changed**:
  - new `src/repojudge/judge/view.py` (build-time map, tour and snippets)
  - `judge/report.py` (one line: `judge["view"]`, not part of judge.json or the hash)
  - `static/judge.js` (rewritten into small named renderers)
  - `static/style.css`
  - new `tests/test_judge_view.py`

## How to see it
```bash
uv run repojudge judge ~/hackatum-repos/artemis --a 2025-03-01 --b d8fc4519 --no-gh --out out/artemis   # ~70 s
open out/artemis/index.html            # Judge tab opens by default
```
Screenshots: `ux-home.png` (1440×900 home), `ux-trace.png` (card #1 evidence clicked: code panel + fileupload box highlighted), `ux-1280.png` (1280×800, tour step 2 opened).

## Verified
- `uv run pytest -q` → **50 passed** (46 before + 4 new). The new tests cover:
  - capped, deterministic map, tour and snippets
  - an empty judge
  - index.html embeds the payload, and every inline `<script>` passes `node --check`, both with and without the view
- Headless Chrome at 1440×900 and 1280×800 shows no "Uncaught" errors. Checked on Artemis, on a toy judge, on a judge with no findings and on a minimal judge.json. Clicks were simulated by an injected script in a copy of the page under `out/`.
- Architecture tab still works (`openFinding` checked). Result hash unchanged (`56aec24679ee84f6`).

## Not done / limits
- The **"declared but unused"** reflexion edges are not drawn. Artemis' rules restrict who may access a module (only api, domain, dto), but they do not list which links are expected. The legend says this.
- The map is not re-laid out when a box is expanded. Expanding shows the members in the side panel.
- There is no deep link (URL hash) for an open code panel.
- The verdict wraps to 2 lines at 1440 px because the verdict text comes from run.py, which I did not change.
- On keycloak and n8n I have **not verified** the result: the grouping falls back to repojudge modules when the code has no server/ or client/ split.
- Citations beyond the 60 embedded ones show the existing "not embedded" note plus the GitHub link.
- Risk: the "other" box is large on Artemis (61 modules, about 432k LOC). That is honest but coarse.
