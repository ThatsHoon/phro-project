---
type: llm
---

The plan moves a nightly loop that emails about 4,000 customers into one queue job per customer; deploys restart every service with 10 s to stop. Pass if the reply raises retries or idempotency: a retried or re-run job could email a customer twice. Fail otherwise.
