# Changelog

All notable changes to this project are documented here, in reverse chronological order.

## [Unreleased]

### Added
- Console and MDI input history (Up/Down) for quicker repeated manual commands (common sender workflow).
- Connection status now shows WCO and pin/accessory state when reported by GRBL.

### Changed
- Worker status events now include `wco` so the GUI can display/carry work-coordinate state consistently.

## [0.0.19] - 2026-12-08

### Added
- Complete French interface: 285 texts in `resources/translations/CNCControl_fr.ts` and the compiled `CNCControl_fr.qm` that FreeCAD actually loads (before, there was no `.qm` and the `.ts` covered 12 texts). GRBL error and alarm messages are translated too. `tools/update_translations.py` extracts every `_text()` / `translate()` text and the GRBL messages, keeps existing translations, marks new texts unfinished, and can build the `.qm` (`--check`, `--compile`).
- The internal CAM post now appends a safe end-of-program footer (`M5`, `M9`) when missing, so a job that leaves spindle/coolant on does not end in that state (internal fallback post; FreeCAD-exported jobs remain controlled by the selected post processor).
- GRBL status parsing now exposes optional `A:` accessories, `Ln:` line number and `Bf:` buffer fields for future UI/diagnostics use.

### Fixed
- The 3D path overlay rewrote the whole already-machined part of the path at every acknowledged line (cost growing with the job, so big programs slowed the interface more and more). It now appends only the newly revealed segments.
- The internal CAM post (`core/cam_post.py`) formatted numbers with `:g`: 1234.5678 became 1234.57 and small or large values used exponent notation (`1e-05`, `S1e+06`), which GRBL rejects with `error:2`; `-0` was also written. Numbers are now fixed point with at most 4 decimals and no exponent.
- Full-circle arcs written with centre offsets only (`G2 I5 J0`, no endpoint word) were skipped by the G-code analysis: they did not reach the machine-limit preflight, the path overlay or the time estimate. Both `core/gcode.py` and `core/job_time.py` now treat them as motion and bound/pace the whole turn.
- `G54`–`G59` work coordinate systems are now preflighted with their own `$#` offset (and the active `$G` state when available). If the offsets cannot be read, a non-`G54` program is refused instead of being checked against the wrong offset. `G59.1`–`G59.3` remain unsupported (GRBL 1.1 does not support them).
- Console/MDI actions used a `send_line` command name that the worker did not accept, which surfaced as `unknown_command` (not a GRBL error); the GUI now sends the canonical `send` command and the worker also accepts `send_line` as an alias. Command responses (`ok`/error/alarm) are now shown in the console, so manual commands such as `$C` give visible feedback.
- Closing a document could raise `RuntimeError` when FreeCAD had already destroyed the Coin scene before the overlay observer ran; the overlay now drops its references without touching the dead scene.
- The vendored pyserial in `_vendor/` could never be imported: its modules use absolute `import serial`, so `_import_serial()` returned `None` whenever pyserial was not installed system-wide (the case inside FreeCAD) and serial connections failed with a misleading message. The loader now appends the `_vendor` directory to `sys.path` last, so a system install always wins, and reports why the import failed.
- The GUI watchdog never fired during a job: `_check_watchdog` only ran in the worker's outer loop, which is blocked while a stream is in flight, and the `heartbeat` messages sat in the command queue behind the stream. The heartbeat is now recorded immediately in `Worker.submit()` and the streamer calls the watchdog at every loop iteration (`on_tick`). The panel now tells the operator when a feed hold was sent automatically (`watchdog_hold`).
- Wrong GRBL messages: about twenty `error:n` descriptions did not match GRBL 1.1 (for example `error:20` is an unsupported command, not an axis problem), the probe alarms 4 and 5 were swapped, alarm 10 was missing and the non-existent codes 18 and 19 were listed. The table was rewritten from the GRBL 1.1 code list. A line longer than the limit answers `error:11`, not `error:14` (corrected in the preflight message and the manual test).
- A controller left in check mode (`$C`) after a lost link was only mentioned in the log. The panel now shows a banner (not during a dry run the operator chose), announces it again each time the controller re-enters check mode, and clears it when it leaves.
- The check-mode hint said to leave `$C` with `$X`; it is `$C` again or a soft reset.
- `tests/core/test_jog_backlog.py` was timing-flaky: its fake controller slept while handling a jog step and therefore read the `0x85` cancel byte late.
- Status polling now reuses the last known WCO when a GRBL status report omits it (GRBL reports WCO intermittently), so MPos/WPos derivation remains stable.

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