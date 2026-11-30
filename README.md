# FreeCAD CNC Control

Drive a GRBL 1.1 controller from FreeCAD, reusing the CAM workbench, post-processors and machine files. The add-on never modifies FreeCAD core.

## Safety warning

This software is under active development. Always test first in GRBL check mode (`$C`) or on the emulator, keep a hardware emergency stop within reach, and never leave a machine running unattended. A software stop is not a substitute for a hardware emergency stop.

## Current status

Working: serial/socket connection, machine state and position, real-time commands (hold, resume, soft reset, overrides), fixed and continuous jog, G-code streaming with character counting, pre-job checks (limits from `$$`, explicit confirmation, check mode), 3D toolpath overlay and progress, `.nc` file loading, re-run of a loaded program, feed/rapid/spindle overrides, exchange log.

Not yet: other controllers, RS-232 parameter discovery, LinuxCNC mode, additional machine types.

## Installation

Install from the FreeCAD Addon Manager using a custom repository:

- URL: `https://github.com/RaphOlivier/freecad-cnc-control`
- Branch: `main`

No GitHub release, tag or ZIP is required.

## First steps

1. Connect to the controller (serial port or socket).
2. Jog the axes and check the position.
3. Load a CAM job or a `.nc` file.
4. Run the preflight check.
5. Run in check mode (`$C`) first, then for real.

## Try without a machine

Launch the virtual controller:

```sh
python tools/fake_grbl_socket.py --port 23232 --feed-clock --delay 0.01
```

Then use *Connect fake GRBL* in the panel (developer mode) or set Socket/127.0.0.1/23232 manually.

## Development

```sh
pip install --group dev
python -m pytest
QT_QPA_PLATFORM=offscreen python -m pytest tests/gui
ruff check freecad tests tools
```

See `AGENTS.md` for repository rules and safety constraints.

## License

LGPL-2.1-or-later. See `LICENSE`.

## Reporting bugs

https://github.com/RaphOlivier/freecad-cnc-control/issues