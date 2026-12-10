"""Tests de la logique du chauffe-eau (modes et commandes)."""

from datetime import datetime

import pytest
from pyoverkiz.enums import OverkizCommand, OverkizCommandParam, OverkizState

from custom_components.cozytouch_ha import dhw

NOW = datetime(2026, 3, 4, 10, 30, 15)
MODE = OverkizState.MODBUSLINK_DHW_MODE
BOOST = OverkizState.MODBUSLINK_DHW_BOOST_MODE
AWAY = OverkizState.MODBUSLINK_DHW_ABSENCE_MODE


def get_from(overrides=None):
    base = {MODE: OverkizCommandParam.MANUAL_ECO_INACTIVE, BOOST: "off", AWAY: "off"}
    base.update(overrides or {})
    return base.get


def names(commands):
    return [c.name for c in commands]


def params(commands):
    return [c.parameters for c in commands]


@pytest.mark.parametrize(
    "overrides,expected",
    [
        ({}, dhw.ELECTRIC),
        ({MODE: OverkizCommandParam.AUTO_MODE}, dhw.ECO),
        ({MODE: OverkizCommandParam.MANUAL_ECO_ACTIVE}, dhw.ECO),
        ({BOOST: "on"}, dhw.PERFORMANCE),
        ({BOOST: "prog"}, dhw.PERFORMANCE),
        ({AWAY: "on", BOOST: "on"}, dhw.OFF),  # l'absence l'emporte
        ({AWAY: "prog"}, dhw.OFF),
        ({MODE: "inconnu"}, dhw.OFF),
    ],
)
def test_current_operation(overrides, expected):
    assert dhw.current_operation(get_from(overrides)) == expected


def test_performance_depuis_electrique_envoie_seulement_le_boost():
    cmds = dhw.operation_commands(dhw.PERFORMANCE, get_from(), NOW)
    assert names(cmds) == [OverkizCommand.SET_BOOST_MODE]
    assert params(cmds) == [[OverkizCommandParam.ON]]


def test_eco_depuis_performance_coupe_le_boost_puis_passe_en_auto():
    cmds = dhw.operation_commands(dhw.ECO, get_from({BOOST: "on"}), NOW)
    assert names(cmds) == [OverkizCommand.SET_BOOST_MODE, OverkizCommand.SET_DHW_MODE]
    assert params(cmds) == [[OverkizCommandParam.OFF], [OverkizCommandParam.AUTO_MODE]]


def test_electrique_depuis_absence_leve_l_absence_d_abord():
    cmds = dhw.operation_commands(dhw.ELECTRIC, get_from({AWAY: "prog"}), NOW)
    assert names(cmds) == [OverkizCommand.SET_ABSENCE_MODE, OverkizCommand.SET_DHW_MODE]
    assert params(cmds)[1] == [OverkizCommandParam.MANUAL_ECO_INACTIVE]


def test_performance_depuis_absence_leve_l_absence_puis_boost():
    cmds = dhw.operation_commands(dhw.PERFORMANCE, get_from({AWAY: "on"}), NOW)
    assert names(cmds) == [OverkizCommand.SET_ABSENCE_MODE, OverkizCommand.SET_BOOST_MODE]


def test_arret_active_l_absence_un_an_dans_une_seule_execution():
    cmds = dhw.operation_commands(dhw.OFF, get_from(), NOW)
    assert names(cmds) == [
        OverkizCommand.SET_DATE_TIME,
        OverkizCommand.SET_ABSENCE_START_DATE,
        OverkizCommand.SET_ABSENCE_END_DATE,
        OverkizCommand.SET_ABSENCE_MODE,
    ]
    start, end = cmds[1].parameters[0], cmds[2].parameters[0]
    assert start["year"] == 2026 and end["year"] == 2027
    assert {k: v for k, v in end.items() if k != "year"} == {k: v for k, v in start.items() if k != "year"}
    assert cmds[3].parameters == [OverkizCommandParam.PROG]


def test_mode_inconnu_refuse():
    with pytest.raises(ValueError):
        dhw.operation_commands("turbo", get_from(), NOW)
