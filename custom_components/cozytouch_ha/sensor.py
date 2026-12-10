"""Capteurs : températures, eau chaude restante, douches, puissance, énergie, temps de fonctionnement."""

from __future__ import annotations

from dataclasses import dataclass

from pyoverkiz.enums import OverkizState

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfEnergy, UnitOfPower, UnitOfTemperature, UnitOfTime, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import CozytouchConfigEntry
from .const import DHW_CONTROLLABLE, DHW_ENERGY_CONTROLLABLE
from .entity import CozytouchEntity


@dataclass(frozen=True, kw_only=True)
class CozytouchSensorDescription(SensorEntityDescription):
    state: str
    controllable: str = DHW_CONTROLLABLE


DESCRIPTIONS = [
    CozytouchSensorDescription(
        key="middle_water_temperature",
        translation_key="middle_water_temperature",
        state=OverkizState.MODBUSLINK_MIDDLE_WATER_TEMPERATURE,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    ),
    CozytouchSensorDescription(
        key="bottom_tank_water_temperature",
        translation_key="bottom_tank_water_temperature",
        state=OverkizState.CORE_BOTTOM_TANK_WATER_TEMPERATURE,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    ),
    CozytouchSensorDescription(
        key="control_water_target_temperature",
        translation_key="control_water_target_temperature",
        state=OverkizState.CORE_CONTROL_WATER_TARGET_TEMPERATURE,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    ),
    CozytouchSensorDescription(
        key="remaining_hot_water",
        translation_key="remaining_hot_water",
        state=OverkizState.CORE_REMAINING_HOT_WATER,
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfVolume.LITERS,
    ),
    CozytouchSensorDescription(
        key="v40",
        translation_key="v40",
        state=OverkizState.CORE_V40_WATER_VOLUME_ESTIMATION,
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        entity_registry_enabled_default=False,
    ),
    CozytouchSensorDescription(
        key="shower_remaining",
        translation_key="shower_remaining",
        state=OverkizState.CORE_NUMBER_OF_SHOWER_REMAINING,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    CozytouchSensorDescription(
        key="expected_showers",
        translation_key="expected_showers",
        state=OverkizState.CORE_EXPECTED_NUMBER_OF_SHOWER,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    CozytouchSensorDescription(
        key="power",
        translation_key="power",
        state=OverkizState.MODBUSLINK_POWER_HEAT_ELECTRICAL,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    CozytouchSensorDescription(
        key="heat_pump_operating_time",
        translation_key="heat_pump_operating_time",
        state=OverkizState.MODBUSLINK_HEAT_PUMP_OPERATING_TIME,
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    CozytouchSensorDescription(
        key="booster_operating_time",
        translation_key="booster_operating_time",
        state=OverkizState.MODBUSLINK_ELECTRIC_BOOSTER_OPERATING_TIME,
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    CozytouchSensorDescription(
        key="energy",
        translation_key="energy",
        controllable=DHW_ENERGY_CONTROLLABLE,
        state=OverkizState.CORE_ELECTRIC_ENERGY_CONSUMPTION,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
    ),
]


async def async_setup_entry(
    hass: HomeAssistant, entry: CozytouchConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        CozytouchSensor(url, coordinator, description)
        for url, device in coordinator.data.items()
        for description in DESCRIPTIONS
        if device.controllable_name == description.controllable and description.state in device.states
    )


class CozytouchSensor(CozytouchEntity, SensorEntity):
    entity_description: CozytouchSensorDescription

    def __init__(self, device_url, coordinator, description: CozytouchSensorDescription) -> None:
        super().__init__(device_url, coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{device_url}-{description.key}"

    @property
    def native_value(self):
        return self.state_value(self.entity_description.state)
