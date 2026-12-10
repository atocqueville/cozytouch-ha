"""Intégration Cozytouch (chauffe-eau Atlantic / Thermor) : API Overkiz, authentification qui tient dans la durée."""

from __future__ import annotations

from dataclasses import dataclass

from pyoverkiz.auth.credentials import UsernamePasswordCredentials
from pyoverkiz.client import OverkizClient

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_create_clientsession

from .auth import AuthManager, CredentialsRefused, RefusalTracker, ServiceUnavailable
from .const import CONF_SERVER, DEFAULT_SERVER, DOMAIN, LOGGER
from .coordinator import CozytouchCoordinator, supported

PLATFORMS = [Platform.WATER_HEATER, Platform.SENSOR, Platform.BINARY_SENSOR, Platform.NUMBER]


@dataclass
class CozytouchData:
    coordinator: CozytouchCoordinator
    auth: AuthManager


type CozytouchConfigEntry = ConfigEntry[CozytouchData]


async def async_setup_entry(hass: HomeAssistant, entry: CozytouchConfigEntry) -> bool:
    session = async_create_clientsession(hass)
    client = OverkizClient(
        server=entry.data.get(CONF_SERVER, DEFAULT_SERVER),
        credentials=UsernamePasswordCredentials(entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD]),
        session=session,
    )
    # Le compteur de refus survit aux rechargements de l'entrée : un refus isolé au démarrage n'est pas définitif.
    tracker = hass.data.setdefault(DOMAIN, {}).setdefault(entry.entry_id, RefusalTracker())
    auth = AuthManager(client=client, tracker=tracker)
    try:
        await auth.login()
        devices = supported(await auth.call("appareils", lambda: client.get_devices(refresh=True)))
    except CredentialsRefused as exc:
        raise ConfigEntryAuthFailed("Identifiants refusés de façon répétée.") from exc
    except ServiceUnavailable as exc:
        raise ConfigEntryNotReady(str(exc)) from exc

    if not devices:
        LOGGER.warning("Aucun chauffe-eau pris en charge sur ce compte.")
    coordinator = CozytouchCoordinator(hass, entry, client=client, auth=auth, devices=devices)
    entry.runtime_data = CozytouchData(coordinator=coordinator, auth=auth)
    await coordinator.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CozytouchConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.coordinator.client.close()
    return unloaded
