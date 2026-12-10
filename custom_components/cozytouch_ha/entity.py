"""Entité de base : un appareil Overkiz du compte."""

from __future__ import annotations

from typing import Any

from pyoverkiz.enums import OverkizState
from pyoverkiz.models import Command, Device

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import CozytouchCoordinator


class CozytouchEntity(CoordinatorEntity[CozytouchCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, device_url: str, coordinator: CozytouchCoordinator) -> None:
        super().__init__(coordinator)
        self.device_url = device_url
        base = device_url.split("#")[0]
        self._attr_unique_id = device_url
        manufacturer = self.device.states.get_value(OverkizState.CORE_MANUFACTURER_NAME) or "Atlantic"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, base)},
            name=self.device.label,
            manufacturer=str(manufacturer),
            model=self.device.controllable_name.split(":")[-1],
        )

    @property
    def device(self) -> Device:
        return self.coordinator.data[self.device_url]

    @property
    def available(self) -> bool:
        return super().available and self.device_url in self.coordinator.data and self.device.available

    def state_value(self, name: str) -> Any:
        return self.device.states.get_value(name)

    async def async_execute(self, commands: list[Command]) -> None:
        await self.coordinator.async_execute(self.device_url, commands)

    async def async_execute_command(self, name: str, *args: Any) -> None:
        await self.async_execute([Command(name=name, parameters=[a for a in args if a is not None])])
