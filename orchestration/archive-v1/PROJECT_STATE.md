# Project state (update at every checkpoint)
- 02:50 Integration branch `soner/counterproof-code` @ 18630ad: repojudge (Samet) + judge/Counterproof (Soner), 46 tests pass, Artemis run OK (hash 697faa9e66d593e2, ~65 s).
- Continuation: launchd `com.soner.hackatum-resume` (every :17/:47, 03:47–09:47) runs `orchestration/resume.sh` → headless Claude only if HEARTBEAT >15 min old. In-session cron 4521c3a0 (:13/:43). Stop all: `touch orchestration/STOP`.
- Clones: `~/hackatum-repos/` (artemis copied, keycloak + n8n full clone started 02:47).
- 10:22 Integration @ 285d029: 7 features merged (see RESUME). Hashes (fresh folder, --no-gh): Artemis 0db94e0abd6061d2, Keycloak 182c9a033445bbf8. Codex wave failed overnight; Claude subagents since 08:55.
