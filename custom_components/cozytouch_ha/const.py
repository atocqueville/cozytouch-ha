"""Constantes de l'intégration Cozytouch (chauffe-eau)."""

from __future__ import annotations

from datetime import timedelta
import logging

DOMAIN = "cozytouch_ha"
LOGGER = logging.getLogger(__package__)

CONF_SERVER = "server"
DEFAULT_SERVER = "atlantic_cozytouch"
SERVERS = {
    "atlantic_cozytouch": "Atlantic Cozytouch",
    "thermor_cozytouch": "Thermor Cozytouch",
    "sauter_cozytouch": "Sauter Cozytouch",
}

# Relecture des événements ; plus rapide tant qu'une commande est en cours d'exécution.
UPDATE_INTERVAL = timedelta(seconds=30)
UPDATE_INTERVAL_EXECUTION = timedelta(seconds=5)

# Appareils pris en charge : le chauffe-eau (pilotage) et son capteur de consommation.
DHW_CONTROLLABLE = "modbuslink:AtlanticDomesticHotWaterProductionMBLComponent"
DHW_ENERGY_CONTROLLABLE = "modbuslink:DHWCumulatedElectricalEnergyConsumptionMBLSystemDeviceSensor"
SUPPORTED_CONTROLLABLES = (DHW_CONTROLLABLE, DHW_ENERGY_CONTROLLABLE)
