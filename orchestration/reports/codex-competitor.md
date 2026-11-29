## 1. Five weaknesses a CHECK24 judge will notice

1. **“Fix first” mostly does not produce fixes.** Keycloak returns 476 survivors but four of its top five are “DECISION NEEDED”; n8n returns 597 survivors, all top five are decisions, and generates no applicable guardrail. That is diagnosis without an executable next step. [Keycloak Top 5](</Users/fazlisonerkiraz/Vaults/HackaTUM-wt/stable-main/results/keycloak/judge.md:7>) · [n8n Top 5](</Users/fazlisonerkiraz/Vaults/HackaTUM-wt/stable-main/results/n8n/judge.md:7>) · [n8n guardrails](</Users/fazlisonerkiraz/Vaults/HackaTUM-wt/stable-main/results/n8n/judge.md:60>)

2. **Traceability is frequently fake precision.** Most top findings cite `Class.java:1` or `file.ts:1` for whole-file metrics. Clicking that opens a package declaration or imports, not the offending logic. Keycloak also drops 96/1,755 citations. “Verified path and range” is not “evidence proves claim.” [Artemis grounds](</Users/fazlisonerkiraz/Vaults/HackaTUM-wt/stable-main/results/artemis/judge.md:11>) · [Keycloak citation result](</Users/fazlisonerkiraz/Vaults/HackaTUM-wt/stable-main/results/keycloak/judge.md:179>)

3. **The ranking is deterministic but not robust.** Artemis has rank intervals up to 1–57; removing one ranking criterion yields top-ten RBO as low as 0.057. Keycloak reaches 0.0. A stable hash with fixed seeds proves repeatable computation, not repeatable judgment. [Artemis rankings](</Users/fazlisonerkiraz/Vaults/HackaTUM-wt/stable-main/results/artemis/judge.md:36>) · [Artemis robustness](</Users/fazlisonerkiraz/Vaults/HackaTUM-wt/stable-main/results/artemis/judge.md:203>) · [Keycloak robustness](</Users/fazlisonerkiraz/Vaults/HackaTUM-wt/stable-main/results/keycloak/judge.md:185>)

4. **The AI-risk bonus is unsupported.** Counting co-author trailers on commits touching today’s top findings—while admitting roughly 30× undercount—is neither detection of AI-generated code nor evidence of architectural risk caused by AI. [n8n before/after bars](</Users/fazlisonerkiraz/Vaults/HackaTUM-wt/stable-main/results/n8n/judge.md:79>)

5. **There is no real-world proof that the ranking predicts anything.** The only validation artifact is four hand-planted defects and four decoys on Artemis, with one seed. That tests detector wiring, not whether the top five anticipate later maintenance pain across the three repositories. [Results: Judge the judge](</Users/fazlisonerkiraz/Vaults/HackaTUM-wt/stable-main/results/README.md:41>)

## 2. What the other teams will build

Most will ship CodeCity/3D maps, dependency graphs, complexity and churn heatmaps, Sonar-style scores, LLM summaries, repository chat, and generated refactoring advice.

They will beat this product on visual polish, immediate module comprehension, exact AST-level line highlighting, concrete fix text, language breadth, and demo simplicity. Several will show one convincing graph-to-code interaction while this product explains SMAA, witnesses, gates, appeals, guardrails, migrations, and hundreds of surviving findings.

## 3. Exactly one winning feature: the Blind Future Trial

**What:** Freeze the repository on 1 March 2025, rank ten files using only information available then, and provide a single **Reveal the future** control. Reveal which predictions were touched by actual bug-fix commits during the next six months, following renames, and compare precision@10 against churn, size, prior commits, and fixed-seed random baselines.

**Why hard to copy:** It requires leakage-free historical checkout, forward rename tracking, reproducible labels, baseline evaluation, and commit-level proof—not an LLM opinion. Most teams cannot manufacture longitudinal validation during judging.

**30-second demo:** “The tool knew nothing after March.” Show sealed top ten → click Reveal → hits link to later fix commits → show `ours 6/10, churn 3/10, random 1.4/10` and zero LLM tokens. If it does not beat baselines on at least two repositories, do not claim victory.

**Why feasible:** Most machinery already exists: temporal isolation, rename-following, baselines and precision metrics are implemented in [commands/retro.py](</Users/fazlisonerkiraz/Vaults/HackaTUM-wt/stable-main/src/repojudge/commands/retro.py:1>), but are buried outside the product narrative.

**≤6-hour build:** extend `commands/retro.py` with per-hit commit evidence; add `--blind-trial` wiring in `cli.py` and `commands/judge.py`; embed `retro.json` through `judge/report.py`; render one reveal panel in `frontend/js/judge/blind_trial.js`; register it in `report/render.py`; extend `tests/commands/test_retro.py`.

## 4. Delete or hide

1. Hide the 120-row “All findings that survived” table and thousands-more counters behind a downloadable audit trail. They recreate the “500 warnings” product you claim to replace.

2. Hide the AI co-author-trailer bar until it measures code-level AI risk. Its current form invites one question you cannot answer: “Which risky code was AI-generated?”