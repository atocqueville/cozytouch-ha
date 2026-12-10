"""Chauffe-eau : consigne, modes (éco, performance, électrique, arrêt), mode absence."""

from __future__ import annotations

from typing import Any

from pyoverkiz.enums import OverkizCommand, OverkizState

from homeassistant.components.water_heater import WaterHeaterEntity, WaterHeaterEntityFeature
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import CozytouchConfigEntry
from .const import DHW_CONTROLLABLE
from .dhw import OPERATIONS, away_off_commands, away_on_commands, current_operation, is_away_on, is_boost_on, operation_commands
from .entity import CozytouchEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: CozytouchConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        CozytouchWaterHeater(url, coordinator)
        for url, device in coordinator.data.items()
        if device.controllable_name == DHW_CONTROLLABLE
    )


class CozytouchWaterHeater(CozytouchEntity, WaterHeaterEntity):
    _attr_name = None
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_supported_features = (
        WaterHeaterEntityFeature.TARGET_TEMPERATURE
        | WaterHeaterEntityFeature.OPERATION_MODE
        | WaterHeaterEntityFeature.AWAY_MODE
        | WaterHeaterEntityFeature.ON_OFF
    )
    _attr_operation_list = OPERATIONS

    @property
    def min_temp(self) -> float:
        return float(self.state_value(OverkizState.CORE_MINIMAL_TEMPERATURE_MANUAL_MODE) or 50)

    @property
    def max_temp(self) -> float:
        return float(self.state_value(OverkizState.CORE_MAXIMAL_TEMPERATURE_MANUAL_MODE) or 65)

    @property
    def native_current_temperature(self) -> float | None:
        return self.state_value(OverkizState.MODBUSLINK_MIDDLE_WATER_TEMPERATURE)

    @property
    def native_target_temperature(self) -> float | None:
        return self.state_value(OverkizState.CORE_WATER_TARGET_TEMPERATURE)

    @property
    def current_operation(self) -> str:
        return current_operation(self.state_value)

    @property
    def is_away_mode_on(self) -> bool:
        return is_away_on(self.state_value)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"boost": is_boost_on(self.state_value)}

    async def async_set_temperature(self, **kwargs: Any) -> None:
        await self.async_execute_command(OverkizCommand.SET_TARGET_DHW_TEMPERATURE, kwargs[ATTR_TEMPERATURE])

    async def async_set_operation_mode(self, operation_mode: str) -> None:
        await self.async_execute(operation_commands(operation_mode, self.state_value, dt_util.now()))

    async def async_turn_away_mode_on(self) -> None:
        await self.async_execute(away_on_commands(dt_util.now()))

    async def async_turn_away_mode_off(self) -> None:
        await self.async_execute(away_off_commands())

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.async_turn_away_mode_off()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.async_turn_away_mode_on()
