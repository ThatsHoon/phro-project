---
name: release
description: "Cuts a new version of Tally: runs version-bump, checks every merged PR since the last tag has a CHANGELOG entry, moves Unreleased under the new version, tags and pushes. Use when the user says release 2.x, cut a release, ship the version, 배포 준비, 릴리스 하자, or tag a new version."
---

# release

1. Make sure `main` is green and nothing is waiting in the merge queue.
2. Run the version-bump skill with the new version.
3. Compare `prs/` (merged since the last tag in `prs/tags.json`) with the Unreleased section of `CHANGELOG.md`; add any missing entry with the changelog skill.
4. Move the Unreleased entries under `## [<version>] - <date>`.
5. Tag `v<version>`, push the tag, add it to `prs/tags.json`; CI builds and uploads.
6. Let customers know: run customer-update-email with the new CHANGELOG section.
7. Post the tag link in #releases.
