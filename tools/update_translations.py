"""Keep the Qt translation file in step with the code.

Usage (from the repository root):

    python tools/update_translations.py            # rewrite the .ts file
    python tools/update_translations.py --check    # exit 1 if it is out of date
    python tools/update_translations.py --compile  # also build the .qm (needs pyside6-lrelease)

Translatable texts are the literals passed to ``_text("...")`` (the context is
the module's ``_CONTEXT``), to ``translate("Context", "...")``, and the GRBL
messages in ``core/grbl_messages.py`` (context ``GrblMessages``). Existing
translations are kept; new texts are written as *unfinished* and must be
translated by hand (or with Qt Linguist); texts no longer in the code are
dropped. FreeCAD loads ``CNCControl_<language>.qm``, so the compiled file is
committed next to the ``.ts``.
"""

from __future__ import annotations

import argparse
import ast
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "freecad" / "cnc_control"
TRANSLATIONS = PACKAGE / "resources" / "translations"
LANGUAGES = {"fr": "fr_FR"}
GRBL_CONTEXT = "GrblMessages"


def _module_context(tree: ast.Module) -> str | None:
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == "_CONTEXT"
            and isinstance(node.value, ast.Constant)
        ):
            return str(node.value.value)
    return None


def extract_sources() -> dict[str, list[str]]:
    """Return ``{context: sorted unique source texts}`` found in the code."""
    found: dict[str, set[str]] = {}
    for path in sorted(PACKAGE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
        context = _module_context(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            args = node.args
            if name == "_text" and context and isinstance(args[0], ast.Constant):
                found.setdefault(context, set()).add(str(args[0].value))
            elif (
                name == "translate"
                and len(args) >= 2
                and isinstance(args[0], ast.Constant)
                and isinstance(args[1], ast.Constant)
                and isinstance(args[1].value, str)
            ):
                found.setdefault(str(args[0].value), set()).add(args[1].value)
    sys.path.insert(0, str(ROOT))
    from freecad.cnc_control.core.grbl_messages import GRBL_ALARMS, GRBL_ERRORS

    for table in (GRBL_ERRORS, GRBL_ALARMS):
        for what, action in table.values():
            found.setdefault(GRBL_CONTEXT, set()).update((what, action))
    return {context: sorted(texts) for context, texts in sorted(found.items())}


def read_ts(path: Path) -> dict[tuple[str, str], str | None]:
    """Return ``{(context, source): translation or None when unfinished}``."""
    if not path.exists():
        return {}
    result: dict[tuple[str, str], str | None] = {}
    for context in ET.parse(path).getroot().iter("context"):
        name = context.findtext("name", "")
        for message in context.iter("message"):
            translation = message.find("translation")
            text = translation.text if translation is not None else None
            unfinished = translation is not None and translation.get("type") == "unfinished"
            result[(name, message.findtext("source", ""))] = (
                None if unfinished or not text else text
            )
    return result


def write_ts(path: Path, language: str, sources: dict[str, list[str]], old) -> None:
    root = ET.Element("TS", version="2.1", language=language)
    for context, texts in sources.items():
        context_element = ET.SubElement(root, "context")
        ET.SubElement(context_element, "name").text = context
        for text in texts:
            message = ET.SubElement(context_element, "message")
            ET.SubElement(message, "source").text = text
            translation = ET.SubElement(message, "translation")
            known = old.get((context, text))
            if known:
                translation.text = known
            else:
                translation.set("type", "unfinished")
    ET.indent(root, space="    ")
    body = ET.tostring(root, encoding="unicode")
    path.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE TS>\n' + body + "\n",
        encoding="utf-8",
    )


def audit(language_code: str) -> tuple[list, list, list]:
    """Return ``(missing, unfinished, obsolete)`` entries of the ``.ts`` file."""
    sources = extract_sources()
    old = read_ts(TRANSLATIONS / f"CNCControl_{language_code}.ts")
    wanted = {(c, t) for c, texts in sources.items() for t in texts}
    missing = sorted(wanted - set(old))
    unfinished = sorted(key for key in wanted & set(old) if old[key] is None)
    obsolete = sorted(set(old) - wanted)
    return missing, unfinished, obsolete


def compile_qm(language_code: str) -> Path:
    tool = shutil.which("pyside6-lrelease") or shutil.which("lrelease")
    if tool is None:
        raise SystemExit("pyside6-lrelease not found: pip install PySide6, then retry")
    ts = TRANSLATIONS / f"CNCControl_{language_code}.ts"
    qm = ts.with_suffix(".qm")
    subprocess.run([tool, str(ts), "-qm", str(qm)], check=True)
    return qm


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="fail if the .ts is out of date")
    parser.add_argument("--compile", action="store_true", help="also build the .qm file")
    args = parser.parse_args(argv)
    status = 0
    for code, language in LANGUAGES.items():
        path = TRANSLATIONS / f"CNCControl_{code}.ts"
        missing, unfinished, obsolete = audit(code)
        if args.check:
            for label, items in (("missing", missing), ("unfinished", unfinished),
                                 ("obsolete", obsolete)):
                for context, text in items:
                    print(f"{path.name}: {label}: [{context}] {text!r}")
            status |= bool(missing or unfinished or obsolete)
            continue
        write_ts(path, language, extract_sources(), read_ts(path))
        print(f"{path.name}: {len(missing)} new, {len(unfinished)} unfinished, "
              f"{len(obsolete)} dropped")
        if args.compile:
            print("built", compile_qm(code).name)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
