---
name: release
description: Cut a release of acme-sdk. Use when the user says "release", "cut a release", "bump the version".
---

1. Bump the version in pyproject.toml.
2. Update CHANGELOG.md with a section for the new version.
3. Commit, tag `v<version>`, push the tag.
