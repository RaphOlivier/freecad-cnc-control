"""Check the self-authored icon assets shipped with the panel."""

import xml.etree.ElementTree as ET

from freecad.cnc_control.gui.icons import ICON_NAMES, icon_path


def test_every_icon_is_a_valid_local_svg():
    assert len(ICON_NAMES) == 27
    for name in ICON_NAMES:
        path = icon_path(name)
        root = ET.parse(path).getroot()
        assert root.tag == "{http://www.w3.org/2000/svg}svg"
        assert root.attrib["viewBox"] == "0 0 24 24"
        assert not any(
            key.endswith("href") for element in root.iter() for key in element.attrib
        )
