"""The alarm texts of the active alarm sensor and the names of the entities."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

NILAN = Path(__file__).resolve().parents[2] / "custom_components" / "nilan"
FILES = [NILAN / "strings.json", *sorted((NILAN / "translations").glob("*.json"))]


@pytest.mark.parametrize("path", FILES, ids=lambda path: path.name)
def test_active_alarm_has_a_text_for_every_code(path) -> None:
    """Same texts as the reset select, plus "no alarm" and manual operation (102)."""
    entity = json.loads(path.read_text(encoding="utf-8"))["entity"]
    texts = entity["sensor"]["active_alarm"]["state"]
    reset = dict(entity["select"]["reset_alarm"]["state"])
    reset.pop("255")
    assert set(texts) == {"0", "102", *reset}
    assert {code: texts[code] for code in reset} == reset


@pytest.mark.parametrize("path", FILES, ids=lambda path: path.name)
def test_fan_power_names_are_distinct(path) -> None:
    """Every fan power number names its fan and its level."""
    numbers = json.loads(path.read_text(encoding="utf-8"))["entity"]["number"]
    names = [
        numbers[f"{fan}_fan_power_at_level_{level}"]["name"]
        for fan in ("supply", "return")
        for level in range(1, 5)
    ]
    assert len(set(names)) == 8
    assert all(name.endswith(str(i % 4 + 1)) for i, name in enumerate(names))
