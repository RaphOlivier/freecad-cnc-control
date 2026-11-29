"""Offline tests for the add-on update script (no FreeCAD, no network)."""

import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "tools" / "update_installed_addon.sh"

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="requires bash and tar")

PACKAGE_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<package format="1" xmlns="https://wiki.freecad.org/Package_Metadata">
  <name>CNC Control</name>
  <version>{version}</version>
</package>
"""


def make_install(tmp_path: Path, version: str) -> Path:
    install = tmp_path / "Mod" / "freecad-cnc-control"
    install.mkdir(parents=True)
    (install / "package.xml").write_text(PACKAGE_TEMPLATE.format(version=version))
    (install / "old.txt").write_text("from the previous version")
    return install


def make_archive(tmp_path: Path, version: str, *, with_metadata: bool = True) -> Path:
    source = tmp_path / "source" / "freecad-cnc-control-main"
    source.mkdir(parents=True)
    if with_metadata:
        (source / "package.xml").write_text(PACKAGE_TEMPLATE.format(version=version))
    (source / "new.txt").write_text("from the downloaded archive")
    archive = tmp_path / "addon.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(source, arcname="freecad-cnc-control-main")
    return archive


def run_script(
    install: Path,
    archive: Path,
    *,
    answer: str = "y\n",
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["CNC_CONTROL_INSTALL_DIR"] = str(install)
    env["CNC_CONTROL_ARCHIVE_URL"] = archive.as_uri()
    env["XDG_DATA_HOME"] = str(archive.parent / "xdg")
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        ["bash", str(SCRIPT)],
        input=answer,
        text=True,
        capture_output=True,
        env=env,
        timeout=30,
        check=False,
    )


def backups_of(archive: Path) -> list[Path]:
    root = archive.parent / "xdg" / "freecad-cnc-control" / "backups"
    return sorted(root.glob("freecad-cnc-control-*")) if root.is_dir() else []


def test_replaces_installation_and_keeps_a_backup(tmp_path: Path):
    install = make_install(tmp_path, "0.0.1")
    archive = make_archive(tmp_path, "0.0.7")
    document = tmp_path / "Documents" / "job.FCStd"
    document.parent.mkdir()
    document.write_text("a FreeCAD document must not be touched")

    result = run_script(install, archive)

    assert result.returncode == 0, result.stderr
    assert "Downloaded version: 0.0.7" in result.stdout
    assert (install / "new.txt").read_text() == "from the downloaded archive"
    assert not (install / "old.txt").exists()
    backups = backups_of(archive)
    assert len(backups) == 1
    assert (backups[0] / "old.txt").exists()
    assert document.read_text() == "a FreeCAD document must not be touched"


def test_cancelling_leaves_the_installation_untouched(tmp_path: Path):
    install = make_install(tmp_path, "0.0.6")
    archive = make_archive(tmp_path, "0.0.7")

    result = run_script(install, archive, answer="n\n")

    assert result.returncode == 0, result.stderr
    assert "Cancelled." in result.stdout
    assert (install / "old.txt").exists()
    assert not (install / "new.txt").exists()
    assert backups_of(archive) == []


def test_invalid_archive_restores_the_previous_installation(tmp_path: Path):
    install = make_install(tmp_path, "0.0.6")
    archive = make_archive(tmp_path, "0.0.7", with_metadata=False)

    result = run_script(install, archive)

    assert result.returncode != 0
    assert "no package.xml" in result.stderr
    assert (install / "old.txt").exists()
    assert not (install / "new.txt").exists()
    assert backups_of(archive) == []


def test_yes_environment_skips_the_prompt(tmp_path: Path):
    install = make_install(tmp_path, "0.0.6")
    archive = make_archive(tmp_path, "0.0.7")

    result = run_script(install, archive, answer="", extra_env={"CNC_CONTROL_YES": "1"})

    assert result.returncode == 0, result.stderr
    assert (install / "new.txt").exists()
    assert len(backups_of(archive)) == 1


def test_missing_install_metadata_is_refused(tmp_path: Path):
    install = tmp_path / "Mod" / "freecad-cnc-control"
    install.mkdir(parents=True)
    archive = make_archive(tmp_path, "0.0.7")

    result = run_script(install, archive)

    assert result.returncode != 0
    assert "No package.xml" in result.stderr
