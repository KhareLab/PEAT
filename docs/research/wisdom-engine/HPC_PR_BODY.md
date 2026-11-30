A configured HPC endpoint could fail to resolve or drift to the wrong endpoint, completed remote tasks could be reopened by late events, and a redesign could request approval before determining whether it would submit remote work. This change keeps endpoint selection explicit, scopes consent to bounded remote workflows, and preserves authenticated access to the resulting artifacts.

- Report an unavailable configured endpoint while conversation, local tools, and visualization continue; do not substitute another endpoint.
- Keep the first terminal task outcome when delayed status or polling responses arrive.
- Validate model plans, retain independently valid fields, and explain rejected fields through run caveats.
- Require explicit `approve hpc` for remote redesign or protocol work; preserve an open proposal during inspection and reject overlapping turns that could consume consent twice.
- Declare the encryption dependency and persist text artifacts as UTF-8 with portable newlines. Cover result delivery and session ownership in regression tests.

Source: `RaghulKS:feat/peat-v2-agent-hpc-integration` at `e749c8411bed3cf5fa597929ee906450d8a0786b`. This includes the later revisions absent from the upstream branch at `2061b9a`. Current upstream `main` (`9deec6d`) is already an ancestor.

Validation on 2026-11-30 in an isolated detached worktree:
- 194 targeted offline backend tests passed: tasks, approval, graph, auth, API, and artifact encoding.
- 49 frontend unit tests passed.
- TypeScript and Vite production build passed.
- Ruff over `backend` and `tests`, plus `git diff --check`, passed.

The historical full-suite counts are not results from this review. Live Amarel/Orbit execution, paid model calls, and browser end-to-end tests were not run. No deployment or production configuration was changed. Wisdom Engine work is excluded.
