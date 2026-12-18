# Changelog

Developer changelog in Keep a Changelog form. PR and ticket IDs stay in this file; it is not written for customers.

## [Unreleased]
### Added
- Dark mode with system setting and per-user override (#506, OPS-466)
- Merge duplicate clients from the client page (#509, OPS-481)
- Profit and Loss report behind `reports_pnl` (#513, OPS-497)
### Fixed
- KRW symbol missing in invoice PDFs, font subset (#507, OPS-470)
- `Retry-After` on 429 responses (#511, OPS-489)
### Changed
- stripe-node 17 (#508, PLAT-102)

## [2.3.0] - 2026-11-17
### Added
- Bulk CSV export from the invoice list (#501, OPS-412)
- Per-workspace payment reminder offsets, migration 0142 (#504, OPS-447)
### Fixed
- Session refresh loop on Safari 17 (#502, OPS-431)
### Changed
- CI caches the pnpm store (#503, PLAT-88)
- TaxCalculator extracted from BillingService (#505, PLAT-91)

## [2.2.0] - 2026-10-20
### Added
- Notes field on invoices (#478, OPS-390)
- Client tags (#481, OPS-395)
### Fixed
- Due dates one day off for workspaces west of UTC (#476, OPS-388)
