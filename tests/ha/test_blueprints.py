"""The blueprints, loaded from the repository and triggered inside Home Assistant."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from homeassistant.components import automation
from homeassistant.components.blueprint import models
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util, yaml as yaml_util

BLUEPRINTS = Path(__file__).resolve().parents[2] / "blueprints" / "automation"
ALARM = "sensor.nilan_active_alarm"
RESET = "select.nilan_reset_alarm"
FAN = "sensor.nilan_supply_fan_speed"
HEATER = "input_boolean.after_heater"
ACTION = "NILAN_RESET_sensor_nilan_active_alarm"


async def _automation(hass: HomeAssistant, path: str, inputs: dict) -> None:
    """Set up an automation from a blueprint file of this repository."""

    @callback
    def load(self, blueprint_path):
        return models.Blueprint(
            yaml_util.load_yaml(BLUEPRINTS / blueprint_path),
            expected_domain=self.domain,
            path=blueprint_path,
            schema=automation.config.AUTOMATION_BLUEPRINT_SCHEMA,
        )

    with patch.object(models.DomainBlueprints, "_load_blueprint", load):
        assert await async_setup_component(
            hass,
            automation.DOMAIN,
            {"automation": {"use_blueprint": {"path": path, "input": inputs}}},
        )
        await hass.async_block_till_done()
    assert len(hass.states.async_entity_ids("automation")) == 1
    state = hass.states.get(hass.states.async_entity_ids("automation")[0])
    assert state.state == "on", "the blueprint does not validate"


async def _press_reset(hass: HomeAssistant, resets: list) -> None:
    """Press the button; returns while the automation waits for the alarm to go.

    async_block_till_done would sit out that wait of two minutes.
    """
    hass.bus.async_fire("mobile_app_notification_action", {"action": ACTION})
    async with asyncio.timeout(5):
        while not resets:
            await asyncio.sleep(0)
    for _ in range(10):
        await asyncio.sleep(0)


@pytest.fixture
async def phone(hass: HomeAssistant):
    """The notifications a phone named "Test Phone" receives."""
    entry = MockConfigEntry(domain="mobile_app")
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={("mobile_app", "test")},
        name="Test Phone",
    )
    hass.states.async_set(ALARM, "0", {"codes": []})
    hass.states.async_set(RESET, "unknown", {"options": []})
    calls = async_mock_service(hass, "notify", "mobile_app_test_phone")
    await _automation(
        hass,
        "nilan/alarm_notification.yaml",
        {"alarm_sensor": ALARM, "reset_select": RESET, "phones": [device.id]},
    )
    return calls


async def test_alarm_is_reported_and_reset(hass: HomeAssistant, phone) -> None:
    """Alarm -> notification with button -> reset -> "gone"."""
    resets = async_mock_service(hass, "select", "select_option")

    hass.states.async_set(RESET, "unknown", {"options": ["19"]})
    hass.states.async_set(ALARM, "19", {"codes": [19]})
    await hass.async_block_till_done()
    assert len(phone) == 1
    # Without the integration there is no text; the message is the plain code.
    assert str(phone[0].data["message"]) == "19"
    assert phone[0].data["data"]["actions"][0]["action"] == ACTION

    # A second alarm changes only the attribute.
    hass.states.async_set(RESET, "unknown", {"options": ["19", "4", "255"]})
    hass.states.async_set(ALARM, "19", {"codes": [19, 4]})
    await hass.async_block_till_done()
    assert len(phone) == 2
    assert "(+ 1 further alarms)" in phone[1].data["message"]

    hass.bus.async_fire("mobile_app_notification_action", {"action": "SOMETHING_ELSE"})
    await hass.async_block_till_done()
    assert resets == []
    await _press_reset(hass, resets)
    assert [str(call.data["option"]) for call in resets] == ["255"]

    hass.states.async_set(ALARM, "0", {"codes": []})
    await hass.async_block_till_done()
    assert len(phone) == 3
    assert phone[2].data["message"] == "The alarm is gone."
    assert len({call.data["data"]["tag"] for call in phone}) == 1


async def test_alarm_that_stays_after_the_reset_is_reported(
    hass: HomeAssistant, phone
) -> None:
    """Two minutes after a reset without effect, the phone is told."""
    resets = async_mock_service(hass, "select", "select_option")
    hass.states.async_set(RESET, "unknown", {"options": ["4"]})
    hass.states.async_set(ALARM, "4", {"codes": [4]})
    await hass.async_block_till_done()
    await _press_reset(hass, resets)
    assert [str(call.data["option"]) for call in resets] == ["4"]
    assert len(phone) == 1

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=121))
    await hass.async_block_till_done()
    assert len(phone) == 2
    assert "still active" in phone[1].data["message"]


async def test_lost_connection_is_not_an_alarm(hass: HomeAssistant, phone) -> None:
    """Unavailable and back without an alarm sends nothing."""
    hass.states.async_set(ALARM, "unavailable")
    await hass.async_block_till_done()
    hass.states.async_set(ALARM, "0", {"codes": []})
    await hass.async_block_till_done()
    assert phone == []


async def test_reset_without_an_alarm_writes_nothing(hass: HomeAssistant, phone) -> None:
    """An old notification's button finds no alarm and does not write."""
    resets = async_mock_service(hass, "select", "select_option")
    hass.bus.async_fire("mobile_app_notification_action", {"action": ACTION})
    await hass.async_block_till_done()
    assert resets == []


@pytest.fixture
async def heater(hass: HomeAssistant):
    """A running heater with running supply air."""
    assert await async_setup_component(
        hass, "input_boolean", {"input_boolean": {"after_heater": {"initial": True}}}
    )
    assert await async_setup_component(hass, "homeassistant", {})
    hass.states.async_set(FAN, "64.0")
    events = []
    hass.bus.async_listen("switched_off", callback(lambda event: events.append(event)))
    await _automation(
        hass,
        "nilan/after_heater_interlock.yaml",
        {
            "fan_speed": FAN,
            "heater": HEATER,
            "when_switched_off": [{"event": "switched_off"}],
        },
    )
    yield events
    # Ends the five-minute timer, which the test package reports as left over.
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "all"}, blocking=True
    )


@pytest.mark.parametrize("speed", ["0.0", "19.9", "unavailable", "unknown"])
async def test_heater_goes_off_without_supply_air(hass: HomeAssistant, heater, speed) -> None:
    """Stopped, too slow or unknown: off, and off again when switched on."""
    hass.states.async_set(FAN, "50.0")
    await hass.async_block_till_done()
    assert hass.states.get(HEATER).state == "on"
    assert heater == []

    hass.states.async_set(FAN, speed)
    await hass.async_block_till_done()
    assert hass.states.get(HEATER).state == "off"
    assert len(heater) == 1

    await hass.services.async_call(
        "input_boolean", "turn_on", {"entity_id": HEATER}, blocking=True
    )
    await hass.async_block_till_done()
    assert hass.states.get(HEATER).state == "off"


async def test_heater_is_never_switched_on(hass: HomeAssistant, heater) -> None:
    """Supply air coming back leaves the heater off."""
    hass.states.async_set(FAN, "0.0")
    await hass.async_block_till_done()
    hass.states.async_set(FAN, "64.0")
    await hass.async_block_till_done()
    assert hass.states.get(HEATER).state == "off"
