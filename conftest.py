"""Make the in-repository packages importable when pytest runs as a script.

Running ``pytest`` puts its own bin directory on ``sys.path``, not the
repository root, so namespace packages under ``freecad/`` would not be found.
``python -m pytest`` already adds the current directory and is unaffected.
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
