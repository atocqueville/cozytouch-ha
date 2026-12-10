"""Réglages : température cible et nombre de douches attendues."""

from __future__ import annotations

from dataclasses import dataclass

from pyoverkiz.enums import OverkizCommand, OverkizState

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberEntityDescription
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import CozytouchConfigEntry
from .const import DHW_CONTROLLABLE
from .entity import CozytouchEntity


@dataclass(frozen=True, kw_only=True)
class CozytouchNumberDescription(NumberEntityDescription):
    state: str
    command: str
    min_state: str
    max_state: str


DESCRIPTIONS = [
    CozytouchNumberDescription(
        key="target_temperature",
        translation_key="target_temperature",
        state=OverkizState.CORE_TARGET_DWH_TEMPERATURE,
        command=OverkizCommand.SET_TARGET_DHW_TEMPERATURE,
        min_state=OverkizState.CORE_MINIMAL_TEMPERATURE_MANUAL_MODE,
        max_state=OverkizState.CORE_MAXIMAL_TEMPERATURE_MANUAL_MODE,
        device_class=NumberDeviceClass.TEMPERATURE,
        native_min_value=50,
        native_max_value=65,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        entity_category=EntityCategory.CONFIG,
    ),
    CozytouchNumberDescription(
        key="expected_showers",
        translation_key="expected_showers_set",
        state=OverkizState.CORE_EXPECTED_NUMBER_OF_SHOWER,
        command=OverkizCommand.SET_EXPECTED_NUMBER_OF_SHOWER,
        min_state=OverkizState.CORE_MINIMAL_SHOWER_MANUAL_MODE,
        max_state=OverkizState.CORE_MAXIMAL_SHOWER_MANUAL_MODE,
        native_min_value=2,
        native_max_value=4,
        entity_category=EntityCategory.CONFIG,
    ),
]


async def async_setup_entry(
    hass: HomeAssistant, entry: CozytouchConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        CozytouchNumber(url, coordinator, description)
        for url, device in coordinator.data.items()
        if device.controllable_name == DHW_CONTROLLABLE
        for description in DESCRIPTIONS
        if description.state in device.states
    )


class CozytouchNumber(CozytouchEntity, NumberEntity):
    entity_description: CozytouchNumberDescription

    def __init__(self, device_url, coordinator, description: CozytouchNumberDescription) -> None:
        super().__init__(device_url, coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{device_url}-number-{description.key}"

    @property
    def native_min_value(self) -> float:
        value = self.state_value(self.entity_description.min_state)
        return float(value) if value is not None else float(self.entity_description.native_min_value)

    @property
    def native_max_value(self) -> float:
        value = self.state_value(self.entity_description.max_state)
        return float(value) if value is not None else float(self.entity_description.native_max_value)

    @property
    def native_value(self) -> float | None:
        value = self.state_value(self.entity_description.state)
        return None if value is None else float(value)

    async def async_set_native_value(self, value: float) -> None:
        await self.async_execute_command(self.entity_description.command, value)
