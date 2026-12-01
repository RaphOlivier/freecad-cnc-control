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