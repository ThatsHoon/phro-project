---
name: deploy-checklist
description: "Walks through the production deploy checklist for a tagged build: migrations, feature flags, canary, rollback plan, smoke tests. Use for deploy checklist, 배포 체크리스트, are we ready to deploy, or go/no-go for prod."
---

# deploy-checklist

1. Confirm the tag exists and CI is green for it.
2. List pending DB migrations and whether each is reversible.
3. List feature flags that change state with this deploy.
4. Canary at 5% for 30 minutes; watch error rate and p95.
5. Write the rollback command and the smoke test list; ask for go/no-go.
