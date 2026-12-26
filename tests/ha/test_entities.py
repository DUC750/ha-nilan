"""Alarm sensor, heating offset and temperature entities inside Home Assistant."""

from __future__ import annotations

from datetime import timedelta

import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from homeassistant.const import STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.translation import async_translate_state
from homeassistant.util import dt as dt_util

from custom_components.nilan.const import DOMAIN

from .test_init import _entry


async def _setup(hass: HomeAssistant):
    entry = _entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    entries = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    return {e.unique_id: e.entity_id for e in entries}


async def _refresh(hass: HomeAssistant) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_active_alarm_shows_the_alarm_as_text(hass: HomeAssistant, mock_unit) -> None:
    """The state is the code of the first alarm, its translation the text."""
    alarm = (await _setup(hass))["active_alarm"]
    assert hass.states.get(alarm).state == "0"
    assert hass.states.get(alarm).attributes["codes"] == []

    mock_unit.input.update({400: 0x82, 401: 72, 404: 19})
    await _refresh(hass)
    state = hass.states.get(alarm)
    assert state.state == "72"
    assert state.attributes["codes"] == [72, 19]
    assert (
        async_translate_state(hass, "72", "sensor", DOMAIN, "active_alarm", None)
        == "E72 Abnormally Low Evaporator Temperature"
    )

    mock_unit.input.update({400: 0, 401: 0, 404: 0})
    await _refresh(hass)
    assert hass.states.get(alarm).state == "0"


async def test_active_alarm_keeps_codes_without_a_text(hass: HomeAssistant, mock_unit) -> None:
    """A code missing in the translations is still shown, as its number."""
    alarm = (await _setup(hass))["active_alarm"]
    mock_unit.input.update({400: 0x81, 401: 99})
    await _refresh(hass)
    assert hass.states.get(alarm).state == "99"


async def test_external_heating_offset_accepts_minus_one(hass: HomeAssistant, mock_unit) -> None:
    """The factory setting -1 can be written; the unique_id is the former one."""
    offset = (await _setup(hass))["room_temperature_neutral_zone"]
    await hass.services.async_call(
        "number", "set_value", {"entity_id": offset, "value": -1}, blocking=True
    )
    await hass.async_block_till_done()
    assert mock_unit.holding[1800] == 0xFF9C
    assert float(hass.states.get(offset).state) == -1


async def test_temperature_entities_use_no_deprecated_attribute(
    hass: HomeAssistant, mock_unit, caplog: pytest.LogCaptureFixture
) -> None:
    """Climate and water heaters still show their temperatures, without warnings."""
    ids = await _setup(hass)
    top = hass.states.get(ids["top_water_heater"]).attributes
    bottom = hass.states.get(ids["bottom_water_heater"]).attributes
    assert top["temperature"] == 55
    assert bottom["temperature"] == 45
    assert hass.states.get(ids["hvac"]).state != STATE_UNKNOWN
    # At the end, and for the whole log: Home Assistant reports each use only once.
    assert "that custom integration 'nilan'" not in caplog.text
    assert "deprecated constant" not in caplog.text
