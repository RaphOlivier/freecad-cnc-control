#!/usr/bin/env bash
# Replace an installed CNC Control add-on with the latest main branch archive.
#
# Run this outside FreeCAD, after closing it. The script validates both
# package.xml files, asks for confirmation, moves the current installation to
# a timestamped backup, then swaps in the downloaded tree. If anything fails
# after the swap, the backup is restored automatically.
#
# Optional environment variables:
#   CNC_CONTROL_INSTALL_DIR   installation directory (auto-detected by default)
#   CNC_CONTROL_ARCHIVE_URL   archive URL (a file:// URL is accepted; used by tests)
#   CNC_CONTROL_YES=1         skip the confirmation prompt (automation only)
#
# No FreeCAD document, serial port or machine is touched by this script.

set -euo pipefail

ADDON_NAME="freecad-cnc-control"
DEFAULT_ARCHIVE_URL="https://github.com/RaphOlivier/freecad-cnc-control/archive/refs/heads/main.tar.gz"
ARCHIVE_URL="${CNC_CONTROL_ARCHIVE_URL:-$DEFAULT_ARCHIVE_URL}"

find_install_dir() {
    local candidate
    for candidate in \
        "$HOME/snap/freecad/common/Mod/$ADDON_NAME" \
        "$HOME/snap/freecad/current/Mod/$ADDON_NAME" \
        "$HOME/.local/share/FreeCAD/Mod/$ADDON_NAME" \
        "$HOME/.FreeCAD/Mod/$ADDON_NAME"; do
        if [ -f "$candidate/package.xml" ]; then
            printf '%s\n' "$candidate"
            return 0
        fi
    done
    return 1
}

read_version() {
    python3 - "$1" <<'PY'
import sys
import xml.etree.ElementTree as ET

namespace = "{https://wiki.freecad.org/Package_Metadata}"
version = ET.parse(sys.argv[1]).getroot().findtext(f"{namespace}version")
if not version:
    raise SystemExit(f"no <version> in {sys.argv[1]}")
print(version.strip())
PY
}

INSTALL_DIR="${CNC_CONTROL_INSTALL_DIR:-}"
if [ -z "$INSTALL_DIR" ]; then
    INSTALL_DIR="$(find_install_dir)" || {
        echo "Cannot find an installed CNC Control add-on." >&2
        echo "Set CNC_CONTROL_INSTALL_DIR to its directory and retry." >&2
        exit 1
    }
fi
if [ ! -f "$INSTALL_DIR/package.xml" ]; then
    echo "No package.xml in $INSTALL_DIR" >&2
    exit 1
fi
INSTALL_DIR="$(cd "$INSTALL_DIR" && pwd)"
installed_version="$(read_version "$INSTALL_DIR/package.xml")"

work_dir="$(mktemp -d)"
backup_dir=""
swapped=0
success=0

cleanup() {
    if [ "$swapped" -eq 1 ] && [ "$success" -eq 0 ] && [ -n "$backup_dir" ]; then
        echo "Update failed: restoring the previous installation." >&2
        mv -- "$INSTALL_DIR" "$work_dir/failed-install" || true
        mv -- "$backup_dir" "$INSTALL_DIR" || true
    fi
    # Only the temporary directory created by this script is removed here.
    rm -rf -- "$work_dir"
}
trap cleanup EXIT

archive="$work_dir/addon.tar.gz"
echo "Downloading $ARCHIVE_URL"
curl --fail --location --silent --show-error "$ARCHIVE_URL" --output "$archive"
tar -xzf "$archive" -C "$work_dir"

extracted="$work_dir/freecad-cnc-control-main"
if [ ! -f "$extracted/package.xml" ]; then
    echo "The downloaded archive has no package.xml." >&2
    exit 1
fi
remote_version="$(read_version "$extracted/package.xml")"

echo "Installed version: $installed_version"
echo "Downloaded version: $remote_version"
if [ "$installed_version" = "$remote_version" ]; then
    echo "Note: this reinstalls the same version."
fi

if [ "${CNC_CONTROL_YES:-0}" != "1" ]; then
    printf "Replace the installed add-on? [y/N] "
    if ! read -r answer; then
        echo "Cancelled."
        exit 0
    fi
    case "$answer" in
        y | Y | yes | YES) ;;
        *)
            echo "Cancelled."
            exit 0
            ;;
    esac
fi

# Keep backups out of the Mod directory so the Addon Manager never lists them
# as separate add-ons.
backup_root="${XDG_DATA_HOME:-$HOME/.local/share}/freecad-cnc-control/backups"
mkdir -p -- "$backup_root"
backup_dir="$backup_root/freecad-cnc-control-$(date +%Y%m%d-%H%M%S)"
mv -- "$INSTALL_DIR" "$backup_dir"
swapped=1
mv -- "$extracted" "$INSTALL_DIR"
new_version="$(read_version "$INSTALL_DIR/package.xml")"
if [ "$new_version" != "$remote_version" ]; then
    echo "Post-swap version mismatch: $new_version != $remote_version" >&2
    exit 1
fi

success=1
echo "CNC Control $new_version installed."
echo "Previous installation kept at: $backup_dir"
echo "Restart FreeCAD before using the workbench."
echo "If the panel still shows the old controls, uninstall and reinstall the add-on from the custom repository: FreeCAD may keep the previous workbench registration cached."
