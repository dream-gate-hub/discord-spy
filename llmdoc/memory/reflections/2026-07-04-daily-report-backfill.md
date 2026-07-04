# Reflection: Daily Report Backfill

## Context

The task added a safe manual daily-report backfill path and tested it against local SQLite data for July 3-5, 2026.

## Lessons

- Manual report runs must bypass the Discord listener entirely. A dedicated `run-report --date YYYY-MM-DD` command makes this explicit and avoids accidental Discord login.
- Date backfills must filter by the UTC+8 report window, not by all `reported=0` rows. The July 4 test showed that all-unreported mode can accidentally pick up far more history than intended.
- Large non-streaming report generations can fail locally even when the provider eventually records the request as successful. For `minimax/minimax-m3`, the 238-message July 4 request consistently disconnected locally around 200 seconds in non-streaming mode, while streaming completed and delivered the report.
- Generated reports should be persisted before webhook delivery. This preserves the full report and payload if Feishu rejects the card or the network fails.
- Messages should only be marked `reported=1` after delivery succeeds. On generation or delivery failure, keeping `reported=0` gives a clean retry path.

## Promotion Candidates

- Keep `REPORT_STREAM=true` as the default for daily reports.
- Keep the deployment guide's manual backfill command near Docker instructions, since operational backfills happen inside the container.
