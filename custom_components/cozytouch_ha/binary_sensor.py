"""Capteurs binaires : chauffe en cours, absence, boost, mode manuel."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pyoverkiz.enums import OverkizCommandParam, OverkizState

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import CozytouchConfigEntry
from .const import DHW_CONTROLLABLE
from .entity import CozytouchEntity

_ON_OR_PROG = (OverkizCommandParam.ON, OverkizCommandParam.PROG)


@dataclass(frozen=True, kw_only=True)
class CozytouchBinaryDescription(BinarySensorEntityDescription):
    state: str
    value_fn: Callable[[Any], bool]


DESCRIPTIONS = [
    CozytouchBinaryDescription(
        key="heating",
        translation_key="heating",
        device_class=BinarySensorDeviceClass.HEAT,
        state=OverkizState.CORE_HEATING_STATUS,
        value_fn=lambda v: str(v).lower() in (OverkizCommandParam.ON, OverkizCommandParam.HEATING),
    ),
    CozytouchBinaryDescription(
        key="absence_mode",
        translation_key="absence_mode",
        state=OverkizState.MODBUSLINK_DHW_ABSENCE_MODE,
        value_fn=lambda v: v in _ON_OR_PROG,
    ),
    CozytouchBinaryDescription(
        key="boost_mode",
        translation_key="boost_mode",
        state=OverkizState.MODBUSLINK_DHW_BOOST_MODE,
        value_fn=lambda v: v in _ON_OR_PROG,
    ),
    CozytouchBinaryDescription(
        key="manual_mode",
        translation_key="manual_mode",
        state=OverkizState.MODBUSLINK_DHW_MODE,
        value_fn=lambda v: v in (OverkizCommandParam.MANUAL, OverkizCommandParam.MANUAL_ECO_INACTIVE),
    ),
]


async def async_setup_entry(
    hass: HomeAssistant, entry: CozytouchConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        CozytouchBinarySensor(url, coordinator, description)
        for url, device in coordinator.data.items()
        if device.controllable_name == DHW_CONTROLLABLE
        for description in DESCRIPTIONS
        if description.state in device.states
    )


class CozytouchBinarySensor(CozytouchEntity, BinarySensorEntity):
    entity_description: CozytouchBinaryDescription

    def __init__(self, device_url, coordinator, description: CozytouchBinaryDescription) -> None:
        super().__init__(device_url, coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{device_url}-{description.key}"

    @property
    def is_on(self) -> bool | None:
        value = self.state_value(self.entity_description.state)
        return None if value is None else self.entity_description.value_fn(value)
