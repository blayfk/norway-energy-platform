# Decisions

| ID | Decision | Choice | Reason |
|---|---|---|---|
| D-001 | Price currency | EUR only | Source currency; NOK conversion can be a later silver table |
| D-002 | Forecast cutoff | Latest forecast run issued at or before 10:00 Oslo time on the day before delivery | Leaves a margin before the day-ahead auction closes, so models never see later information. Verify the current gate-closure time |
| D-003 | Load and cross-border flows | Deferred | Add after the core pipeline works |
| D-004 | Market type column | Not added | Add only if intraday prices are introduced |
| D-005 | Ingestion location | Inside Databricks (first Job task), with GitHub Actions as fallback | Outbound test on 2026-12-09 reached all sources |
| D-006 | Price source | hvakosterstrommen.no as the bridge while ENTSO-E's API was returning backend timeouts | Same Nord Pool day-ahead prices; ENTSO-E module to be added behind the same silver schema once the API is stable |