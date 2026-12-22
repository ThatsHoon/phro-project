---
name: incident-postmortem
description: "Writes a blameless postmortem for a production incident: timeline from alerts and chat, impact, root cause, action items. Use for postmortem, 장애 보고서, incident review, or RCA for last night's outage."
---

# incident-postmortem

1. Build the timeline from alert times and the incident channel export.
2. State customer impact: who, how long, what they could not do.
3. Find the root cause with five whys; no names in the cause.
4. List action items with owners and due dates in `postmortems/<date>-<slug>.md`.
