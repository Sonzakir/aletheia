# appeal-ui: what-if line + "Not useful → appeal" (branch `soner/feat-appeal-ui`, frontend only)
**What**
- Every top-5 card and ranked row shows "What if: <action> → <effect> (rank #a → #b)" tagged "computed by the tool, not an LLM".
  `rank_after: null` → "leaves the ranking", equal → "stays #N"; not repeated when the effect already says it. Older judge.json: tangle `counterfactual` fallback; neither → no line (none invented).
- "Not useful → appeal" (rows: "Not useful") opens an inline form: 4 preset reasons, details (required for "other"), and a name remembered in localStorage. Appeals are stored per repo + commit B (`repojudge.appeals.v1:<repo>@<sha>`). Appealed items are muted and labelled "Appeal pending", with "Undo appeal".
- The home bar "N appeals pending — Download appeals.json" downloads `{"version":1,"appeals":[{id,reason,by,at}]}` (Blob) and says: put it into `out/<repo>/` and re-run judge. The store starts from the `appealed:` entries in `J.appeals`, so a new download keeps appeals that were already applied. Withdrawals also count as pending.
- Appeals section: a "Reader appeals" box sits apart from the tool's gate rejections. It lists applied, pending and withdrawal-pending appeals, plus `appeals_unmatched` as "Appeal for a finding that no longer exists". The section title counts tool rejections only.
- Robustness: "Not-useful rate: X of Y shown findings appealed by readers (Z%) … Tricorder keeps this below 10%". Without `appeal_stats`, a "no reader appeals read yet" line is shown.
- Accessibility: fieldset/legend, label on every input, `aria-expanded`/`aria-controls`, a `role=alert` error, Esc closes the form, and focus goes back to the button. All states are shown as text, never by colour alone.
- Fix: the ranked table was 1315 px wide in an 835 px column. File names now wrap, so it fits (816 px).
- After merging `stable/main` (DEC-004), the code is in `frontend/js/judge/{whatif,appeals}.js` (`APP_FILES` in `report/render.py`), with CSS appended to `frontend/style.css`. I also added `--blue`/`--blue-w` as aliases of `--acc`/`--acc-w`, because the new style.css had dropped them and Judge evidence links lost their colour.
**Run / check**
- `uv run pytest -q tests/judge/test_appeal_ui.py`: node renders the Judge tab with a small fake DOM (`tests/judge/fake_dom_judge.js`). It covers old judge.json (no `what_if`), the new contract, and form → store → download → undo, including blocked browser storage.
- Screenshots (1440×900, headless Chrome, 0 "Uncaught"):
  - `appeal-ui.png`: the real Artemis report in a clean browser profile.
  - `appeal-ui-{card,form,panel,rows}.png`: **handcrafted** `what_if`/`appeal_stats` values (`appeal-ui-variant.py` + `appeal-ui-scene.js`), not backend output.
  - `appeal-ui-real-{whatif,appeals}.png`: **real backend output** (`soner/feat-real-gates`: `/tmp/real-gates-m-artemis`, `/tmp/real-gates-keycloak-appeals`), re-rendered with this frontend. Artemis: 125 what-if lines, 25 "leaves the ranking"; Keycloak: 2 applied, 1 unmatched, rate 0.7%.

**Real numbers (Artemis, `--no-gh`, fresh folders)**: judge hash `0db94e0abd6061d2` both before and after (519 findings, 317 appeals). The frontend does not change the ranking.
**pytest**: 136 passed (incl. `tests/test_architecture.py`).
**Not done**
- Not run as one merged branch with `soner/feat-real-gates` (checked by re-rendering its output). The downloaded file lands in Downloads; the user moves it.
