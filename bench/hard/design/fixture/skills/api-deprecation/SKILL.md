---
name: api-deprecation
description: "Plans and announces the deprecation of a public API endpoint or field: sunset date, Deprecation and Sunset headers, docs banner, and the notice text. Use for deprecate this endpoint, API 지원 종료, sunset v1, or deprecation notice."
---

# api-deprecation

1. Pick the sunset date (at least 6 months out) and the replacement endpoint.
2. Add `Deprecation` and `Sunset` headers to the endpoint's responses.
3. Add a banner to the endpoint's docs page.
4. Draft the notice text; customer-update-email sends it to API key owners.
