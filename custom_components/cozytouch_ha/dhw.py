"""Logique du chauffe-eau (modbuslink:AtlanticDomesticHotWaterProductionMBLComponent), sans dépendance à Home Assistant.

Reprise du comportement de l'intégration Overkiz officielle : modes (éco, performance, électrique, arrêt), mode absence
(« arrêt »), mode boost, consigne. Les modes sont des chaînes identiques aux constantes `STATE_*` de Home Assistant.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from pyoverkiz.enums import OverkizCommand, OverkizCommandParam, OverkizState
from pyoverkiz.models import Command

ECO = "eco"
OFF = "off"
PERFORMANCE = "performance"
ELECTRIC = "electric"
OPERATIONS = [ECO, OFF, PERFORMANCE, ELECTRIC]

GetState = Callable[[str], Any]

_ON_OR_PROG = (OverkizCommandParam.ON, OverkizCommandParam.PROG)


def is_boost_on(get: GetState) -> bool:
    return get(OverkizState.MODBUSLINK_DHW_BOOST_MODE) in _ON_OR_PROG


def is_away_on(get: GetState) -> bool:
    return get(OverkizState.MODBUSLINK_DHW_ABSENCE_MODE) in _ON_OR_PROG


def is_eco_on(get: GetState) -> bool:
    return get(OverkizState.MODBUSLINK_DHW_MODE) in (
        OverkizCommandParam.MANUAL_ECO_ACTIVE,
        OverkizCommandParam.AUTO_MODE,
    )


def current_operation(get: GetState) -> str:
    """Mode courant. L'absence l'emporte (le chauffe-eau est alors à l'arrêt), puis le boost, puis l'éco."""
    if is_away_on(get):
        return OFF
    if is_boost_on(get):
        return PERFORMANCE
    if is_eco_on(get):
        return ECO
    if get(OverkizState.MODBUSLINK_DHW_MODE) == OverkizCommandParam.MANUAL_ECO_INACTIVE:
        return ELECTRIC  # « manuel » : on garde la convention des états d'un chauffe-eau Home Assistant
    return OFF


def away_off_commands() -> list[Command]:
    return [Command(name=OverkizCommand.SET_ABSENCE_MODE, parameters=[OverkizCommandParam.OFF])]


def boost_commands(boost: str) -> list[Command]:
    return [Command(name=OverkizCommand.SET_BOOST_MODE, parameters=[boost])]


def away_on_commands(now: datetime) -> list[Command]:
    """Active l'absence pour un an. Les dates doivent correspondre à l'horloge de l'appareil ; toutes les commandes
    partent dans une seule exécution (envoyées une à une, l'API répond « trop de requêtes »)."""
    start = {
        "month": now.month,
        "hour": now.hour,
        "year": now.year,
        "weekday": now.weekday(),
        "day": now.day,
        "minute": now.minute,
        "second": now.second,
    }
    end = {**start, "year": now.year + 1}
    return [
        Command(name=OverkizCommand.SET_DATE_TIME, parameters=[start]),
        Command(name=OverkizCommand.SET_ABSENCE_START_DATE, parameters=[start]),
        Command(name=OverkizCommand.SET_ABSENCE_END_DATE, parameters=[end]),
        Command(name=OverkizCommand.SET_ABSENCE_MODE, parameters=[OverkizCommandParam.PROG]),
    ]


def operation_commands(operation: str, get: GetState, now: datetime) -> list[Command]:
    """Commandes qui amènent le chauffe-eau dans le mode demandé (une seule exécution)."""
    if operation == OFF:
        return away_on_commands(now)
    commands: list[Command] = []
    if operation not in OPERATIONS:
        raise ValueError(f"Mode inconnu : {operation}")
    if is_away_on(get):
        commands.extend(away_off_commands())
    if operation == PERFORMANCE:
        commands.extend(boost_commands(OverkizCommandParam.ON))
        return commands
    if is_boost_on(get):
        commands.extend(boost_commands(OverkizCommandParam.OFF))
    target = OverkizCommandParam.AUTO_MODE if operation == ECO else OverkizCommandParam.MANUAL_ECO_INACTIVE
    commands.append(Command(name=OverkizCommand.SET_DHW_MODE, parameters=[target]))
    return commands
