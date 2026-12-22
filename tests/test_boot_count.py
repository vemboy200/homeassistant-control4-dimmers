"""Tests for the boot count sensor."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.components.sensor import SensorExtraStoredData
from homeassistant.const import EntityCategory
from homeassistant.helpers import entity_registry as er

from custom_components.control4_dimmers.const import DOMAIN
from custom_components.control4_dimmers.manager import Control4Manager
from custom_components.control4_dimmers.models import DeviceState
from custom_components.control4_dimmers.sensor import (
    Control4BootCountSensor,
    async_setup_entry,
)


async def _setup(manager: Control4Manager, registered: str | None = None) -> list:
    """Set up the sensor platform; the list grows as entities are added."""
    registry = MagicMock()
    registry.async_get_entity_id.side_effect = lambda _domain, _platform, unique_id: (
        registered if unique_id.endswith("_boot_count") else None
    )
    manager._hass.data[er.DATA_REGISTRY] = registry
    hass = MagicMock()
    hass.data = {DOMAIN: {"entry": {"manager": manager}}}
    added: list = []
    await async_setup_entry(hass, MagicMock(entry_id="entry"), added.extend)
    return added


def _boot_count(added: list) -> list[Control4BootCountSensor]:
    return [e for e in added if isinstance(e, Control4BootCountSensor)]


@pytest.mark.parametrize("device_type", ["dimmer", "keypad", "outlet", None])
async def test_created_once_on_the_first_report(
    manager: Control4Manager, dimmer_state: DeviceState, device_type: str | None
) -> None:
    """Any device type gets the sensor, but only once it reports a count."""
    dimmer_state.device_type = device_type
    manager.devices[dimmer_state.ieee_address] = dimmer_state
    added = await _setup(manager)
    assert _boot_count(added) == []

    dimmer_state.update_from_mqtt({"boot_count": 60})
    manager.notify_listeners()
    manager.notify_listeners()
    (sensor,) = _boot_count(added)
    assert sensor.native_value == 60
    assert sensor.unique_id == f"{dimmer_state.ieee_address}_boot_count"

    dimmer_state.update_from_mqtt({"boot_count": 61})
    assert sensor.native_value == 61


async def test_diagnostic_and_disabled_by_default(
    manager: Control4Manager, dimmer_state: DeviceState
) -> None:
    """It stays out of the way until someone enables it."""
    dimmer_state.update_from_mqtt({"boot_count": 60})
    manager.devices[dimmer_state.ieee_address] = dimmer_state
    (sensor,) = _boot_count(await _setup(manager))
    assert sensor.entity_category is EntityCategory.DIAGNOSTIC
    assert not sensor.entity_registry_enabled_default


async def test_returns_after_reload_with_the_last_count(
    manager: Control4Manager, dimmer_state: DeviceState
) -> None:
    """A registered sensor comes back before the next report, value included."""
    manager.devices[dimmer_state.ieee_address] = dimmer_state
    (sensor,) = _boot_count(await _setup(manager, "sensor.test_boot_count"))
    last = SensorExtraStoredData(native_value=60, native_unit_of_measurement=None)
    with patch.object(
        sensor, "async_get_last_sensor_data", AsyncMock(return_value=last)
    ):
        await sensor.async_added_to_hass()
    assert sensor.native_value == 60
