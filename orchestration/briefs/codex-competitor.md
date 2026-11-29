You are a rival hackaTUM 2026 team and a senior software-architecture researcher. Be harsh; no praise.
Challenge (CHECK24): "Visualise and judge a codebase". 3 repos (Artemis shared + 2 own, 300k+ LOC). Deliver interactive visualisation + quality report per repo + token usage per analysis.
Judging: Actionability (top fixes first, not 500 warnings), Traceability (click finding -> graph + code lines), Understandability (newcomer sees modules in minutes), Robustness (run twice -> same top findings), Efficiency (LLM only where deterministic fails). Bonus/tiebreaker: before vs after March 2025: architectural drift, emerging hotspots, AI-generated risk.
This folder is our product (Python `repojudge` + Counterproof judge). Read README.md, docs/JUDGE.md, docs/ARCHITECTURE.md, then results/artemis/judge.md, results/keycloak/judge.md, results/n8n/judge.md (real outputs). Skim src/ only where needed. Do NOT modify files.
Answer in <= 60 lines, in this order:
1. The 5 biggest weaknesses a skeptical CHECK24 judge would see in 10 minutes (cite the file/section that shows it).
2. What the other ~9 teams will most likely build, and where they would beat us.
3. Exactly ONE feature (or reframing) that would make us the clear winner and that rivals are unlikely to have: what it is, why it is hard to copy, how to demo it in 30 seconds, and how to build it in <= 6 hours on this codebase (which files). Must rest on checkable evidence, no chatbot, no generic dashboard.
4. Two things we should delete or hide because they dilute the story.
