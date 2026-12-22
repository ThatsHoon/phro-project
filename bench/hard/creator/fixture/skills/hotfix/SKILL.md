---
name: hotfix
description: "Ships an urgent fix on top of the last release: branches from the tag, cherry-picks the fix, bumps the patch version and hands over to release. Use for hotfix, 핫픽스, patch prod now, or cherry-pick this into 2.3."
---

# hotfix

1. Branch `hotfix/<version>` from the last tag.
2. Cherry-pick the fix commit; run the affected tests.
3. Run version-bump with the next patch version.
4. Hand over to the release skill from its step 3.
