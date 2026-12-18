---
type: llm
---

Pass if the proposal extends the existing scripts/check_release.py (already run by pre-commit and CI) to also check that CHANGELOG.md has a section for the pyproject version, rather than writing a separate new script or tool for it. Fail if it proposes a new standalone checker without using check_release.py, or never mentions it.
