---
name: release
description: Cuts a release of the app: version bump, changelog, tag, store upload. Use when the user says "release", "배포 준비" or asks to ship a version.
---

# release

1. Make sure main is green.
2. Bump the version in `pyproject.toml`.
3. Move the Unreleased entries of `CHANGELOG.md` under the new version.
4. Write the customer release notes by hand into `notes/<version>.md` from the changelog entries.
5. Tag `v<version>` and push the tag; CI uploads to the stores.
