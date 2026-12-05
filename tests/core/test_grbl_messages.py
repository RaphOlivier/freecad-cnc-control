"""Tests for GRBL error/alarm human messages (audit 2, section 3.6)."""

from freecad.cnc_control.core.grbl_messages import (
    describe_alarm,
    describe_error,
)


def test_known_error_has_description_and_action():
    title, action = describe_error(14)
    assert "79" in title or "line" in title.lower()
    assert action


def test_unknown_error_falls_back():
    title, action = describe_error(999)
    assert "999" in title
    assert action


def test_known_alarm_has_description_and_action():
    title, action = describe_alarm(1)
    assert "limit" in title.lower()
    assert "unlock" in action.lower() or "move" in action.lower()

# GRBL 1.1 defines error codes 1-17 and 20-38 (18 and 19 do not exist) and
# alarm codes 1-10: https://github.com/gnea/grbl/wiki/Grbl-v1.1-Interface
_OFFICIAL_ERROR_CODES = set(range(1, 18)) | set(range(20, 39))
_OFFICIAL_ALARM_CODES = set(range(1, 11))


def test_every_grbl_1_1_code_is_described_and_none_is_invented():
    from freecad.cnc_control.core.grbl_messages import GRBL_ALARMS, GRBL_ERRORS

    assert set(GRBL_ERRORS) == _OFFICIAL_ERROR_CODES
    assert set(GRBL_ALARMS) == _OFFICIAL_ALARM_CODES
    for table in (GRBL_ERRORS, GRBL_ALARMS):
        for code, (what, action) in table.items():
            assert what.strip() and action.strip(), code


def test_error_20_is_an_unsupported_command_not_an_axis_problem():
    title, _ = describe_error(20)
    assert "unsupported" in title.lower()


def test_line_too_long_is_error_11_not_14():
    title11, action11 = describe_error(11)
    assert "too long" in title11.lower() and "79" in action11
    assert "stored" in describe_error(14)[0].lower()  # EEPROM startup line


def test_probe_alarms_are_not_swapped():
    assert "starting state" in describe_alarm(4)[0].lower()
    assert "did not touch" in describe_alarm(5)[0].lower()
    assert "second switch" in describe_alarm(10)[0].lower()
