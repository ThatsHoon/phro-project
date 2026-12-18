---
name: version-bump
description: "Bumps the version number across package.json, the mobile app manifests and the API's version constant, keeping them in sync, without tagging. Use for bump the version, 버전 올려, set version to 2.4.0, or version mismatch."
---

# version-bump

1. Read the current version from `package.json`.
2. Write the new version to `package.json`, `apps/mobile/app.json`, `apps/mobile/android/app/build.gradle` (versionName and versionCode + 1) and `api/version.py`.
3. Check all four agree; do not commit or tag.
