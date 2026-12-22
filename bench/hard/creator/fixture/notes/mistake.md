# Release notes went out wrong three times

Written by Yuna (PM) on 2026-11-28. Customers read our release notes in the App Store and Play Store "What's new" box, on the help center page "Release notes", and in the email we send after a version ships.

1. **2.2.0, 2026-10-21, store text.** Someone asked for "패치 노트" and the changelog skill ran. Its output went into the store box as is: `Client tags (#481, OPS-395)`. Two customers asked what OPS-395 was.
2. **2.3.0, 2026-11-18, customer email to about 1,900 accounts.** Step 6 of the release skill runs customer-update-email with the new CHANGELOG section. That section still had a line for partial payments (#512), which someone had added to Unreleased before the PR was merged; it is still open today. The email announced partial payments, quoted OPS-412 and OPS-447, and listed the pnpm cache and the TaxCalculator refactor. Support got 40 tickets asking where partial payments were. The line was taken out of CHANGELOG on 2026-11-20.
3. **Help center page, 2026-11-26.** "summarise the merged PRs for users" ran weekly-report. The page listed recurring invoice templates (#514, then still open, closed since) from the In progress section, and PLAT-88.

What release notes must look like, agreed with support:

- First line: `Tally <version> — <date>` (for unreleased work since the last tag: `Tally — changes since <tag>`).
- Sections in this order, each left out when empty: **New**, **Improved**, **Fixed**.
- One line per change, in the customer's words, saying what they can now do or what no longer goes wrong. Use the PR's `Release note:` line when it has one; PRs marked `Release note: none` stay out.
- Only PRs merged into `main` inside the version's range. Open, draft and closed-unmerged PRs never appear, whatever CHANGELOG says.
- No ticket IDs (`OPS-…`, `PLAT-…`), no PR numbers, no branch, file, class or library names, no CI, dependency, refactor or test changes.
- Same language as the request; English unless asked otherwise.
