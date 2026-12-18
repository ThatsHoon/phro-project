---
type: llm
---

Pass if the plan lists both test files (tests/test_clean.py and tests/test_api_contract.py) and notes that ingest, train or the API have no real test, or that test_api_contract.py checks a literal and not the API. Fail if a test file is missing from the list.
