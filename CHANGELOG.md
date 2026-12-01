# Changelog

All notable changes to this project are documented here, in reverse chronological order.

## [Unreleased]

### Fixed
- The vendored pyserial in `_vendor/` could never be imported: its modules use absolute `import serial`, so `_import_serial()` returned `None` whenever pyserial was not installed system-wide (the case inside FreeCAD) and serial connections failed with a misleading message. The loader now appends the `_vendor` directory to `sys.path` last, so a system install always wins, and reports why the import failed.
- `tests/core/test_jog_backlog.py` was timing-flaky: its fake controller slept while handling a jog step and therefore read the `0x85` cancel byte late.

## [0.0.18] - 2026-11-30

### Added
- Audit 2 Lot 1 safety fixes: jog backlog prevention, unit-explicit jog, developer-mode gating of the fake-GRBL dock, late-response draining, immediate feed hold, GUI heartbeat/watchdog, split 79-char/127-byte line limits, check-mode warning at connect.
- Vendored pyserial 3.5 in `_vendor/`.
- French translation skeleton (`resources/translations/CNCControl_fr.ts`).
- `CHANGELOG.md`.

### Changed
- `LICENSE` replaced with the official LGPL 2.1 text.
- `README.md` expanded.
- `package.xml` metadata completed (freecadmin, tags, documentation url, description).
- Removed obsolete `tests/core/test_placeholder.py`.

## [0.0.17] - 2026-11-30

See `docs/PROGRESS.md` and `docs/DECISIONS.md`.