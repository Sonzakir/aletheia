Implemented honest verdicts, Fix/Decide grouping, and evidence-based decision questions.

- Changed judge domain/command, report renderers, Judge-tab JS/CSS, and tests.
- Feature-safe suite: `165 passed, 6 deselected`; full run: `165 passed`, 6 sandbox-blocked localhost LLM tests.
- Artemis: 1,463 candidates, 517 shown, top 4 Fix + 1 Decide.
- Keycloak: 778 candidates, 270 shown, top 1 Fix + 4 Decide.
- Ranking hashes unchanged and reproduced: Artemis `efb469f04791130d`; Keycloak `eb51309b9998212a`; n8n `aa6648adc766fbdc`.
- Fresh n8n run not performed; existing real result was used for rendering tests.
- Full handoff: [verdict-decide.md](/Users/fazlisonerkiraz/Vaults/HackaTUM-wt/verdict-decide/docs/reports/verdict-decide.md)