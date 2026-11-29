STATUS: NEEDS_OWNER

# Progress log

- 2026-11-09: framing interview done (16 waves), deliverables written (docs/FRAMING.md, AGENTS.md, docs/LAUNCH_PROMPT.md).
- 2026-11-09: public GitHub repository created (README only). Owner machine: Kubuntu, git, gh, Python 3.14 installed.
- 2026-11-10: handoff package for the orchestrator written (docs/handoff/). No code written yet.

## Next
E0 in docs/LAUNCH_PROMPT.md (repository skeleton, CI on 3 systems).
- 2026-11-11: handoff package merged into main (commit 6bf35dd, by the owner).
- 2026-11-11: E0 done: repository skeleton, CI on 3 systems (core+worker+style), LGPL-2.1-or-later LICENSE, provisional package.xml, placeholder test.

## Next
E1: inspect installed FreeCAD API (read-only, freecadcmd); record findings in docs/DECISIONS.md.
- 2026-11-11: E1 done: installed FreeCAD 1.1.4 (snap) inspected read-only; post-processor discovery mechanism, official GRBL post license, _TempObject precedent and workbench layout recorded in docs/DECISIONS.md (E1-01..E1-06).

## Next
E2: GRBL 1.1 protocol parsing in core/ (ok, errors, alarms, status reports), from the GRBL 1.1 documentation.
- 2026-11-11: E2 done: GRBL 1.1 protocol parser in core/grbl_protocol.py (18 tests, ruff clean), merged with green CI.
- 2026-11-11: dev container added (.devcontainer/) so the project can be developed in GitHub Codespaces from a browser, with no local machine. Matches CI (Python 3.12, pytest, ruff); build-essential and socat included for the future compiled-GRBL integration tests (E3). Optional script .devcontainer/install-freecad-appimage.sh for read-only FreeCAD inspection (snap is not available inside containers; AppImage fallback per docs/FRAMING.md).

## Next
E3-E8: core communication testable without FreeCAD (see docs/LAUNCH_PROMPT.md); checkpoints after E6 and E8.
- 2026-11-11: git policy change (owner decision): direct pushes to `main` are allowed; the "the owner merges" rule was removed from AGENTS.md (sections 8.7 and 8.8). Force-push remains forbidden.
- 2026-11-11: E3 done: fake GRBL emulator plus in-memory, socket and pty transports; 27 tests green (see docs/FAILURES.md for the pty line-discipline incident).

## Next
E4: character-counting streamer with prioritized real-time commands.
- 2026-11-11: E4 done: CharacterCountingStreamer (core/streamer.py) with character counting, push/ack separation, error stop+drain, alarm abort, unsendable-line detection; 10 tests against the fake GRBL (see docs/FAILURES.md).

## Next
E5: connection manager (connect/disconnect, welcome handshake, status polling) on top of transports + streamer.
- 2026-11-11: E5 done: GrblConnection (handshake, send_line, poll_status, streaming, close); 9 tests.

## Next
E6: worker process owning the transport (thread), JSON command/event protocol toward the GUI, pyserial serial transport (real hardware path, still behind the fake for tests).
- 2026-11-18: E6 done: Worker thread + JSON command/event protocol (connect, send, status, stream, disconnect, shutdown); 10 tests, 55 total.

## Next
E7: real serial transport (pyserial behind the fake), stream cancellation; then passation review point.
- 2026-11-19: E7 done: read timeouts (connect/send/status), out-of-band stream cancellation, SerialTransport (pyserial, loop:// testable); worker rewritten whole after partial-patch incident (see docs/FAILURES.md).

## Next
E8: end of the communication core; then passation checkpoint #2 before the FreeCAD part (E9+).
- 2026-11-23: E7 final round: bounded reads, pytest-timeout in CI, fake-serve race fixed (stop_fake joined before silent-link scenarios). 62 tests green locally.

## Next
- 2026-11-28: development resumed from a fresh clone on the owner's machine. `main` is at 899de7f (E8.2 merged). 68 test functions are defined; CI on that commit is green on Linux and Windows, while the macOS job was cancelled by runner capacity (no test failure). The local Python has no pytest or pip, so tests could not be rerun locally.
- 2026-11-28: plan drift identified. `docs/LAUNCH_PROMPT.md` assigns E7 to G-code analysis and E8 to pre-job checks, but the merged E7/E8 work delivered serial robustness, dev dependencies and explicit connection state. G-code parsing, machine-limit checks, explicit confirmation and GRBL check mode are still absent. This is safety-critical scope: owner decision requested in `docs/OPEN_QUESTIONS.md` before writing code.
- 2026-11-28: GitHub MCP connected from the project with a fine-grained PAT stored outside the repo; local `opencode.json` added and documented as TOOL-01. Local pytest is unavailable (`No module named pytest`); CI remains the test gate.
- 2026-11-28: local commits `e9a851a` and `dd956ab` pushed to `origin/main` (fast-forward, no force). Git uses a local credential helper that reads the PAT file without storing the token in configuration (TOOL-02).
- 2026-11-28: owner confirmed the plan-drift option: fill the missing E7/E8 scope before E9. E7 (G-code analysis) added in `core/gcode.py` with 6 tests; 73 passed, 1 skipped locally, ruff clean.
- 2026-11-28: E8 (plan) added: `$$` settings reading, `core/preflight.py` travel/confirmation checks, worker `settings` and `preflight` events, explicit confirmation gate for real streams and `$C` check mode. 85 passed, 1 skipped locally, ruff clean.
- 2026-11-28: CI #21 green on Linux, Windows and macOS for `f4aaa32`.
- 2026-11-28: independent review of E7/E8 found safety gaps (stream not bound to preflight, injected `$C`, arc bounds, WCO). Owner approved fixes before E9. Step 1: analyser hardening (exact arc extrema, R direction, helix, G38/G10/G43 detection); 89 passed, 1 skipped, ruff clean.
- 2026-11-28: step 2: preflight applies WCO from status, refuses unknown WCO and unanalysed motion, and validates job lines against injected `$`/real-time bytes; 10 preflight tests green.
- 2026-11-28: step 3: worker binds streams to an accepted preflight for identical lines, rechecks `$$`/WCO at stream time, latches early cancels, makes shutdown out-of-band, and verifies `$C` deactivation. 100 passed, 1 skipped, ruff clean.
- 2026-11-28: CI #24 failed on the intermediate commit `1fa4485` (preflight required a work offset that the worker did not yet supply); CI #25 is green on Linux, Windows and macOS for `521aeea`. Final state is green; no force-push or history rewrite was used.

## Next
Owner: on this snap setup, uninstall and reinstall `0.0.13` from the custom repository (the update script replaces files but does not refresh the panel), restart FreeCAD, restart the fake GRBL with `python tools/fake_grbl_socket.py --port 23232 --feed-clock --delay 0.01`, click *Connect fake GRBL*, then repeat steps 4-8 of manual procedure 03 (E11 path overlay) to check the full program view, the highlighted active line, the active parameters, the time bar and the job duration. Re-add the custom repository entry first if it disappeared from the preferences. Agent resumes with E12 after the owner's feedback.
- 2026-11-28: E9 step 1: out-of-band real-time bytes (hold/resume/reset/jog_cancel/status_query) and explicit `$J=G91` jog steps in the worker/fake GRBL. 106 passed, 1 skipped, ruff clean.
- 2026-11-28: E9 step 2: Qt compatibility adapter and injectable FreeCAD host, with offscreen Qt tests in CI; PySide6 added to the dev group per owner approval. 4 GUI tests green locally.
- 2026-11-28: E9 step 3: Qt worker bridge (events pumped on the GUI thread) and docked panel with connection/status/real-time/fixed and continuous jog. 16 GUI tests green locally.
- 2026-11-28: E9 step 4: workbench entry point and one reusable dock, corrected `package.xml` metadata and icon, manual procedure 01 written. 18 GUI tests green locally.
- 2026-11-28: push blocked: the fine-grained PAT lacked repository permission `Workflows: write`, required to update `.github/workflows/ci.yml`. Owner granted it; all E9 commits were pushed and `main` is aligned with `origin/main`. No force-push or history rewrite used.
- 2026-11-28: CI #28/#29 failed only on `ubuntu-latest` in the GUI step: PySide6 could not import because `libEGL.so.1` is absent from the runner. The adapter now reports both binding errors. Owner approved installing `libegl1` on the Linux CI runner; the workflow now does so before the GUI tests.
- 2026-11-28: CI #30 is green on Linux, Windows and macOS for `e68b58e` (core/worker 106 passed + 1 skipped, GUI 18 passed, ruff clean). All automated tests are headless in CI. E9 code is complete; the only remaining check is the FreeCAD integration smoke test in manual procedure `docs/manual-tests/01-e9-workbench.md` (E9 in `LAUNCH_PROMPT.md` explicitly assigns it to the owner). The add-on installs via an Addon Manager custom repository (URL + branch `main`); no release or ZIP is required.
- 2026-11-28: owner installed the add-on through the Addon Manager custom repository and reported that it behaves correctly. E9 is complete; work continues with E10.
- 2026-11-28: E10 step 1: pure-Python GRBL post-processing core with `(OP: ...)` comments and removal of preflight-forbidden codes. 112 passed, 1 skipped, ruff clean.
- 2026-11-28: E10 step 2: FreeCAD adapter reads the selected Job's active operations, namespaced `CNCControl_SendJob` command, explicit confirmation, preflight and check-mode choice in the panel. 27 headless GUI tests green locally; full suite 112 passed + 1 skipped, ruff clean. Commit `4327d11` pushed.
- 2026-11-28: E10 step 3: loopback fake-GRBL socket helper and French manual procedure `docs/manual-tests/02-e10-cam-job.md` written for the owner. The remaining E10 check is that FreeCAD integration in the manual procedure; all automated tests are headless in CI.
- 2026-11-28: owner re-ran manual procedure 01: the panel anchors but could not reach the bottom edge, and turned white when floating/tabified. Added a scrollable panel with a small minimum size, explicit all-area/floating dock features, host-palette propagation, and logging of real-time events. Manual procedures 01 and 02 now give exact loopback commands and expected log lines. 30 GUI tests green locally.
- 2026-11-28: CI #41 green on Linux, Windows and macOS. Owner reported that Addon Manager did not offer an update: initially believed that 1.1.4 compares metadata versions for manifest packages, so `package.xml` moved from `0.0.1` to `0.0.2`; manual procedure 01 documents uninstall/reinstall as the immediate fallback. No Python code changed. (This version-based conclusion was corrected on 2026-11-29, see E10-03.)
- 2026-11-28: owner's loopback connection failed with `connect_failed: transport closed before the welcome message`. Root cause: the Worker never called `open()` on the factory-created transport, so socket/serial links were never established. Added a no-op default `Transport.open()`, an explicit open in the Worker with cleanup on failure, and a loopback socket test using the default factory. `package.xml` is now `0.0.3` so Addon Manager can offer the fix. 113 passed, 1 skipped, 30 GUI passed, ruff clean.
- 2026-11-28: owner still saw a white panel after tabifying the dock with the Model panel and floating it. Verified Qt palette propagation/style-sheet behaviour and FreeCAD's application-wide QSS; added a local stylesheet for the scroll viewport/content, applied the host palette to every panel child, and reapplied it on `topLevelChanged`. `package.xml` is now `0.0.4`. GUI tests green locally.
- 2026-11-29: owner reported that `0.0.4` made the CNC panel permanently white and that CAM job sending still failed with `job_failed: No module named 'PathUtils'`. Verified in the FreeCAD 1.1.4 tag that `PathUtils` lives in `PathScripts`; replaced the top-level import with an `InList` traversal equivalent to `PathScripts.PathUtils.findParentJob`, with cycle-safe headless tests. `package.xml` bumped to `0.0.5`. The theme regression is being corrected next.
- 2026-11-29: reverted the `0.0.4` panel-wide stylesheet/palette change that caused the permanent white background. Verified that FreeCAD's QSS resolves variables before `qApp->setStyleSheet()` and that its `QMainWindow, QDockWidget` rule does not cover Qt's `QDockWidgetGroupWindow`. The workbench now styles only that floating container with the resolved dock colour, enables `WA_WindowPropagation`, and reapplies the host palette to its own dock/panel. `package.xml` is `0.0.6`; 114 core/worker passed, 35 GUI passed, ruff clean locally. CI pending. Owner must recheck both manual procedures.
- 2026-11-29: owner reported that *Mise à jour* still never appears. Verified the AddonManager revision pinned by FreeCAD 1.1.4 (`937b687`), the custom-repo startup path, installer method selection and update checkers, plus the owner's `user.cfg` and installed folder. A custom repo is a WORKBENCH installed from ZIP and checked only via git; the snap exposes no git executable to FreeCAD and the install has no `.git`, so `check_package`'s version comparison never runs. Corrected E10-03 and both manual procedures: uninstall/reinstall stays the supported Addon-Manager path.
- 2026-11-29: owner chose an explicit update helper. Added `tools/update_installed_addon.sh` (validated archive, explicit confirmation, timestamped backup, automatic rollback) and five offline tests in `tests/tools` using a `file://` archive; CI runs them on Linux/macOS. `package.xml` is `0.0.7` and both manual procedures document the script.
- 2026-11-29: owner confirmed all fake-GRBL connection checks pass, but the tabbed-then-floating group still turned both docks white. Found the real cause: Qt keeps docks in a `QDockWidgetGroupWindow` flagged as docked, so `topLevelChanged` never fires and the previous theme hook never ran. Added an event filter on the dock (`ParentChange`/`Show`) and `WA_StyledBackground` on the container; verified with a real grouped offscreen drag using FreeCAD's QSS. `package.xml` is `0.0.8`; 36 GUI tests green locally; CI #52 green.
- 2026-11-29: owner confirmed on FreeCAD 1.1.4 that the white background is fixed with `0.0.8` and that the floating-panel movement stopping at the screen edge is normal desktop behaviour, not a defect. E9/E10 are complete; E11 starts.
- 2026-11-29: E11 step 1: pure `PathProgress` mapping acknowledged lines to path prefixes, `stream_progress` worker events and `wpos` in status events. 120 core/worker tests green, ruff clean.
- 2026-11-29: E11 step 2: temporary Coin overlay (planned path, revealed prefix, tool marker), document-deletion observer and panel/workbench wiring. 43 headless GUI tests green; no document object is created.
- 2026-11-29: E11 code complete and `package.xml` bumped to `0.0.9`; French manual procedure 03 written for the owner. Core/worker 120, GUI 43 and tools 5 tests green, ruff clean.
- 2026-11-29: CI #56 green on Linux, Windows and macOS for `c23ece2`. Owner ran procedure 03 on FreeCAD 1.1.4 / Ubuntu Core 24 (snap 2904): no extra document object (E11 criterion met), but the trace jumped from grey to green and "Preflight" was mistaken for check mode. The burst is caused by the virtual controller acknowledging all buffered lines at once; added opt-in `--delay` pacing to `tools/fake_grbl_socket.py` (default unchanged), clarified the run-mode dialog and procedure 03. No add-on version change. 8 tools tests, ruff and diff check green.
- 2026-11-29: owner confirmed the path now reveals progressively, but the red marker only showed the start and end positions. Root cause: pacing only the `ok` bytes let the emulator apply a whole TCP packet of motion at once. The tool now feeds one line at a time so WPos and progress advance together, and the panel polls status at 100 ms during a stream instead of 500 ms (realtime `?`, no motion). `package.xml` is `0.0.10`; 44 GUI and 9 tools tests green locally.
- 2026-11-29: owner reported the marker still froze during a job while jog moved it. Second root cause: the worker serves queued `status` commands only after the blocking stream handler finishes. The streamer now forwards interleaved status reports from the same byte stream, and the panel uses out-of-band `status_query` during streaming. 122 core and 45 GUI tests green.
- 2026-11-29: owner requested detection of available serial ports. Added read-only `list_serial_ports()` in `core/transport.py`, injected into the panel, with a *Detect ports* button populating the port field. No device is opened before an explicit Connect. 124 core and 46 GUI tests green.
- 2026-11-29: owner asked why job time/feeds differ from the CAM simulation. Added opt-in `--feed-clock` to the fake GRBL tool: distance and modal F drive the pacing, `--delay` is a floor and `--rapid` sets the rapid rate. 11 offline tool tests green; manual procedure 03 updated.
- 2026-11-29: owner saw "Detected 0 serial port(s)" and asked for a simpler way to connect to the fake GRBL. Added a *Connect fake GRBL* button that selects Socket/127.0.0.1/23232 and connects in one click; those values are also the defaults. Enumeration stays read-only and no real port is accessed by the agent. `package.xml` bumped to `0.0.12`.
- 2026-11-29: owner confirmed the marker now follows the trace but wanted smoother motion. The feed clock samples each move at 50 Hz, exposes intermediate positions through `FakeGrbl.set_machine_position`, and the tool answers real-time `?` bytes while pacing; the panel polls at 25 ms (40 Hz) from the first `stream_line` event. The line's `ok` still marks the end of the move. 126 core/worker, 48 GUI and 13 tool tests green.
- 2026-11-29: owner asked to see the executed code synchronised with real motion. The streamer now emits `on_sent(line, code)` before waiting for the acknowledgement; the worker publishes `stream_line` and the panel shows the text in *Current line* while the marker moves. Progress and the revealed path still follow acknowledgements only.
- 2026-11-29: owner reported that the update script changed the files but the FreeCAD panel still showed the old controls; uninstall/reinstall was needed. Verified the installed copy was already `0.0.12` with the new strings. Documented that an Addon Manager reinstall is the reliable refresh on this snap setup and made the script print that warning.
- 2026-11-29: owner asked for the whole program with the active line, exposed modal parameters, a temporal progress bar with total/remaining time, and a pace matching the computed job time. Added `core/job_time.py`: one shared clock drives the panel estimate and the fake GRBL's `--feed-clock`, using modal F/G0-G3, real arc length, G20/G21, G4 dwells and 500 mm/min rapids (the emulator's `$110-$112`). The panel now shows the full G-code in a read-only view with the executing line highlighted and scrolled into view, an *Active parameters* label, and a time bar interpolated per line with remaining time. `package.xml` bumped to `0.0.13`; 130 core/worker, 51 GUI and 15 tool tests green locally.
- 2026-11-29: CI runs #63/#64 were red on Linux/macOS because they call the bare `pytest` executable, which does not add the repository root to `sys.path`; the tool test could not import `freecad` at collection. Added a root `conftest.py` to insert the repository root, matching local `python -m pytest`. No add-on code changed; all three suites green with bare `pytest` locally. CI #65 was queued before this fix, so its result is not representative.
