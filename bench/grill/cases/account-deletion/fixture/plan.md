# Plan: let users delete their account

Users have asked for a "Delete my account" button. Plan:

1. Add a button on the settings page that calls `DELETE /api/account`.
2. The endpoint deletes the user row and everything that belongs to the user.
3. Show a goodbye page.

Open points I still need to check:
- Which database do we run on? The delete query may differ.
- Do we already keep an audit log somewhere, or do I need to add one?

Target: ship by Friday.
