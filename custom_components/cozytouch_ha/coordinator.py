"""Coordinateur : relit les événements Overkiz, exécute les commandes, avec la couche d'authentification maison."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pyoverkiz.client import OverkizClient
from pyoverkiz.enums import EventName, ExecutionState
from pyoverkiz.exceptions import BaseOverkizError, InvalidEventListenerIdError, NoRegisteredEventListenerError
from pyoverkiz.models import Action, Command, Device

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .auth import AuthManager, CredentialsRefused, ServiceUnavailable
from .const import LOGGER, SUPPORTED_CONTROLLABLES, UPDATE_INTERVAL, UPDATE_INTERVAL_EXECUTION

if TYPE_CHECKING:
    from . import CozytouchConfigEntry


def supported(devices: list[Device]) -> dict[str, Device]:
    """Garde les appareils pris en charge (chauffe-eau et son capteur de consommation)."""
    return {d.device_url: d for d in devices if d.controllable_name in SUPPORTED_CONTROLLABLES}


class CozytouchCoordinator(DataUpdateCoordinator[dict[str, Device]]):
    """Lit les événements toutes les 30 s (5 s pendant l'exécution d'une commande)."""

    config_entry: CozytouchConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: CozytouchConfigEntry,
        *,
        client: OverkizClient,
        auth: AuthManager,
        devices: dict[str, Device],
    ) -> None:
        super().__init__(hass, LOGGER, config_entry=entry, name="cozytouch", update_interval=UPDATE_INTERVAL)
        self.client = client
        self.auth = auth
        self.devices = devices
        self.data = devices
        self.executions: dict[str, set[str]] = {}
        self.reload_requested = False

    # ------------------------------------------------------------------ lecture

    async def _async_update_data(self) -> dict[str, Device]:
        try:
            try:
                events = await self.auth.call("événements", self.client.fetch_events)
            except (InvalidEventListenerIdError, NoRegisteredEventListenerError):
                # Écouteur d'événements expiré : on en recrée un et on relit tout l'état.
                await self.auth.call("écouteur", self.client.register_event_listener)
                self.devices = supported(await self.auth.call("appareils", lambda: self.client.get_devices(refresh=True)))
                return self.devices
        except CredentialsRefused as exc:
            raise ConfigEntryAuthFailed("Identifiants refusés de façon répétée.") from exc
        except ServiceUnavailable as exc:
            raise UpdateFailed(str(exc), retry_after=exc.retry_after) from exc
        except BaseOverkizError as exc:
            raise UpdateFailed(f"{type(exc).__name__} : {exc}") from exc

        self.reload_requested = False
        for event in events:
            self._handle(event)
        if self.reload_requested:
            self.hass.config_entries.async_schedule_reload(self.config_entry.entry_id)
        if not self.executions:
            self.update_interval = UPDATE_INTERVAL
        return self.devices

    def _handle(self, event: Any) -> None:
        name = event.name
        url = getattr(event, "device_url", None)
        if name == EventName.DEVICE_STATE_CHANGED and url in self.devices:
            for state in event.device_states:
                self.devices[url].states[state.name] = state
        elif name == EventName.DEVICE_AVAILABLE and url in self.devices:
            self.devices[url].available = True
        elif name in (EventName.DEVICE_UNAVAILABLE, EventName.DEVICE_DISABLED) and url in self.devices:
            self.devices[url].available = False
        elif name == EventName.DEVICE_CREATED and url not in self.devices:
            self.reload_requested = True
        elif name == EventName.DEVICE_REMOVED and url in self.devices:
            del self.devices[url]
        elif name == EventName.EXECUTION_REGISTERED:
            self.executions.setdefault(event.exec_id, set())
            self.update_interval = UPDATE_INTERVAL_EXECUTION
        elif name == EventName.EXECUTION_STATE_CHANGED and event.new_state in (
            ExecutionState.COMPLETED,
            ExecutionState.FAILED,
        ):
            self.executions.pop(event.exec_id, None)

    # ------------------------------------------------------------------ commandes

    async def async_execute(self, device_url: str, commands: list[Command]) -> None:
        """Exécute des commandes d'un appareil en une seule exécution (l'API les traite dans l'ordre)."""
        if not commands:
            return
        actions = [Action(device_url=device_url, commands=commands)]
        try:
            exec_id = await self.auth.call(
                "commande",
                lambda: self.client.execute_action_group(label="Home Assistant", actions=actions),
            )
        except CredentialsRefused as exc:
            raise ConfigEntryAuthFailed("Identifiants refusés de façon répétée.") from exc
        except ServiceUnavailable as exc:
            raise HomeAssistantError(f"Service indisponible : {exc}") from exc
        except BaseOverkizError as exc:
            raise HomeAssistantError(str(exc)) from exc
        self.executions.setdefault(exec_id, set()).update(c.name for c in commands)
        self.update_interval = UPDATE_INTERVAL_EXECUTION
        self.async_update_listeners()
        self._schedule_refresh()
        LOGGER.debug("Exécution %s lancée : %s", exec_id, [c.name for c in commands])
