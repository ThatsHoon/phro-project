# Account deletion

Users can delete their account from Settings.

- Settings gets a "Delete account" button.
- Deleting sets `users.deleted_at`; a deleted user can no longer log in and disappears from the app.
- A nightly job hard-deletes users whose `deleted_at` is older than 30 days (`DELETE FROM users WHERE ...`).
- Ship this week.

Open points: which table holds users? Do we use Postgres?
