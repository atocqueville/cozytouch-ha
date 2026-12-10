"""Assistant de configuration : identifiants Cozytouch, serveur, vérification de la connexion."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from pyoverkiz.auth.credentials import UsernamePasswordCredentials
from pyoverkiz.client import OverkizClient

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import SelectOptionDict, SelectSelector, SelectSelectorConfig

from .auth import AuthManager, CredentialsRefused, ServiceUnavailable
from .const import CONF_SERVER, DEFAULT_SERVER, DOMAIN, SERVERS
from .coordinator import supported


class CozytouchConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _check(self, server: str, username: str, password: str) -> tuple[str | None, int]:
        """Connexion d'essai : (code d'erreur ou None, nombre de chauffe-eau trouvés)."""
        client = OverkizClient(
            server=server,
            credentials=UsernamePasswordCredentials(username, password),
            session=async_create_clientsession(self.hass),
        )
        auth = AuthManager(client=client)
        try:
            await auth.check_credentials()
            devices = supported(await auth.call("appareils", lambda: client.get_devices(refresh=True)))
        except CredentialsRefused:
            return "invalid_auth", 0
        except ServiceUnavailable:
            return "cannot_connect", 0
        finally:
            await client.close()
        return None, len(devices)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            username = user_input[CONF_USERNAME].strip()
            await self.async_set_unique_id(username.lower())
            self._abort_if_unique_id_configured()
            error, count = await self._check(user_input[CONF_SERVER], username, user_input[CONF_PASSWORD])
            if error:
                errors["base"] = error
            elif not count:
                errors["base"] = "no_devices"
            else:
                return self.async_create_entry(title=username, data={**user_input, CONF_USERNAME: username})
        options = [SelectOptionDict(value=key, label=label) for key, label in SERVERS.items()]
        schema = vol.Schema(
            {
                vol.Required(CONF_USERNAME, default=(user_input or {}).get(CONF_USERNAME, "")): str,
                vol.Required(CONF_PASSWORD): str,
                vol.Required(CONF_SERVER, default=(user_input or {}).get(CONF_SERVER, DEFAULT_SERVER)): SelectSelector(
                    SelectSelectorConfig(options=options)
                ),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            error, _ = await self._check(entry.data[CONF_SERVER], entry.data[CONF_USERNAME], user_input[CONF_PASSWORD])
            if error:
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]})
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): str}),
            description_placeholders={"username": entry.data[CONF_USERNAME]},
            errors=errors,
        )
