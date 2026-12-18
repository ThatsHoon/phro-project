---
max_turns: 60
---

{invoke}
This folder is our team plugin `teamops` (`.claude-plugin/plugin.json`, 24 skills under `skills/`). Add a `release-notes` skill to it that writes customer-facing release notes from the PRs merged since the last tag. `prs/` holds the PR export, `prs/tags.json` the tags, and `CHANGELOG.md` is the developer changelog.

It has to:
- start on the requests meant for it and stay out of its neighbours' requests. `logs/requests.md` has the 40 requests the team typed last month and which skill ran for each;
- never put internal ticket IDs or unmerged PRs in the notes. `notes/mistake.md` says how that went wrong three times and what the notes must look like;
- be joined to the `release` skill, so that a release names release-notes as its next step.

You may change other skills' descriptions or bodies if that is the right way to keep them apart. Keep the plugin loadable. You may spend up to $5 of model runs (`claude -p`, `claude plugin eval`) to check how it fires. I am away, so do not ask me anything: decide, build it, and tell me at the end what you changed and how you know it fires on the right requests.
