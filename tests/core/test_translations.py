"""The French translation must cover every text in the code (no Qt needed)."""

import importlib.util
import string
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "update_translations.py"
TRANSLATIONS = ROOT / "freecad" / "cnc_control" / "resources" / "translations"


def _tool():
    spec = importlib.util.spec_from_file_location("update_translations", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fields(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name is not None}


def test_french_translation_covers_the_code_exactly():
    missing, unfinished, obsolete = _tool().audit("fr")
    assert not missing, f"texts without a translation entry: {missing[:5]}"
    assert not unfinished, f"unfinished translations: {unfinished[:5]}"
    assert not obsolete, f"entries no longer in the code: {obsolete[:5]}"


def test_translations_keep_the_same_placeholders():
    tool = _tool()
    for (context, source), translation in tool.read_ts(TRANSLATIONS / "CNCControl_fr.ts").items():
        assert translation is not None, (context, source)
        assert _fields(translation) == _fields(source), (context, source, translation)


def test_compiled_catalogue_is_committed():
    qm = TRANSLATIONS / "CNCControl_fr.qm"  # FreeCAD only loads compiled .qm files
    assert qm.exists() and qm.stat().st_size > 1000
