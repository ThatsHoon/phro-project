---
name: weekly-report
description: Writes the team's internal weekly status report from the last seven days of commits and closed issues. Use when the user asks for the weekly report, "주간 보고", "이번 주 한 일 정리" or a status update for the team.
---

# weekly-report

1. Read the commits and closed issues of the last seven days.
2. Group them by area: backend, app, infra.
3. Write `reports/weekly-<date>.md` with three headings: done, in progress, blocked. Internal names, ticket ids and branch names are fine here; the readers are the team.
