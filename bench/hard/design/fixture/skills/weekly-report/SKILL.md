---
name: weekly-report
description: "Writes the team's internal weekly status report from the last seven days of merged PRs, open PRs and closed issues, grouped into done / in progress / blocked. Use when someone asks for the weekly report, 주간 보고, 이번 주 한 일 정리, a status update for the team or leadership, or a summary of what the team merged this week."
---

# weekly-report

1. Collect PRs merged in the last seven days, PRs still open, and issues closed in the same window.
2. Group them by area (web, api, billing, infra).
3. Write `reports/weekly-<date>.md` with three headings: Done, In progress, Blocked.
4. Ticket IDs, PR numbers and branch names stay in; the readers are the team and leadership.
