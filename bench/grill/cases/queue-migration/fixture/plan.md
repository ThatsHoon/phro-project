# Plan: move the nightly report emails from cron to a job queue

Today a cron entry on the app server runs `python -m reports.send_all` at 02:00 and emails about 4,000 customers their daily report. It sometimes runs past 06:00 and blocks other cron jobs.

Plan:
1. Add a job queue and one worker process.
2. Replace the loop in `reports/send_all.py` with one job per customer.
3. Remove the cron entry.

Open points I still need to check:
- Which queue library should we use? Do we already depend on one?
- Is Redis already running in production, or do I need to set it up?

Target: next sprint.
