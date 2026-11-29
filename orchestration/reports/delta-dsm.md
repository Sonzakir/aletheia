# Delta DSM: before vs after March 2025 (branch soner/feat-delta-dsm)

**Pitch line (real Artemis, A 2025-02-28 93eba08f → B d8fc4519):** one 40-module matrix (of 89 declared modules, rest folded into "other") shows 387 new, 24 removed and 163 changed module dependencies since A; 15 are unchanged. Two cycle blocks stand out: 21 server modules and 19 client modules.

## What was built
- `judge/dsm.py` `build_delta_dsm`: module x module import lines at A and B (prod files, cross-module). Each cell is `new` / `removed` / `changed` / `same` (delta DSM, Smaling & de Weck 2007; matrix beats node-link above ~20 nodes, Ghoniem 2004).
- Cap: at most 40 modules. Modules in a cycle at B come first, then by import lines; the rest folds into `(other modules)`. Up to 10 importing files per cell (file table, deduplicated). Payload ~215 KB on Artemis/Keycloak.
- Order = dependency structure at B: topological order of the cycle groups (SCCs), providers first, each cycle one contiguous block. So marks above the diagonal are upward, cycle-closing imports. Fully sorted, no hash-seed or input-order dependence (tested).
- `run.py` `_change_view` adds `change.dsm` (and collects importing files per pair). The result hash is untouched (it covers only top/findings/appeals ids).
- UI: `static/delta_dsm.js` `renderDeltaDsm(section, change)`, one hook line in `renderChange` (judge.js), added to `APP_FILES`. SVG, no libraries. Colour-blind safe: shading = one hue; + = new, − = removed, dark outline = changed, dashed box = cycle; legend. A/B toggle swaps the shading. Hover: "a → b: A n lines → B m lines"; click: up to 10 importing files.

## Verification
- Hashes before → after: Artemis 0db94e0abd6061d2 → 0db94e0abd6061d2; Keycloak 182c9a033445bbf8 → 182c9a033445bbf8 (baseline run from a clean export of HEAD dfe5a22).
- Keycloak: 40 of 94 modules, 74 new, 1 removed, 298 changed, 173 same.
- Headless Chrome at 1280x800 and 1440x900: no "Uncaught"; hover tip, click file list and A/B toggle checked (white cells: 24 at B = removed, 387 at A = new). Screenshot: `orchestration/reports/delta-dsm.png`.
- `uv run pytest -q`: 93 passed (88 before + 5 new in `tests/test_delta_dsm.py`: cap, input-order and hash-seed determinism, provider-first order, cycle block, cell classes, small cycles kept).

## Limits
- Order and cycles come from B; a cycle that existed only at A is not drawn as a block.
- The diagonal blocks are big on these repos (Keycloak: almost one tangle), which is the honest finding, not a layout bug.
