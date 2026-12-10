"""Tests de la couche d'authentification (sans Home Assistant, avec un faux client)."""

from datetime import datetime, timedelta, timezone

import pytest
from pyoverkiz.exceptions import (
    CozyTouchBadCredentialsError,
    MaintenanceError,
    NoSuchDeviceError,
    NotAuthenticatedError,
    TooManyRequestsError,
)

from custom_components.cozytouch_ha.auth import (
    REFUSALS_BEFORE_REAUTH,
    REFUSAL_WINDOW,
    AuthManager,
    CredentialsRefused,
    RefusalTracker,
    ServiceUnavailable,
)


class FakeClient:
    def __init__(self, login_results=None):
        self.login_results = list(login_results or [])
        self.logins = 0

    async def login(self, register_event_listener=True):
        self.logins += 1
        result = self.login_results.pop(0) if self.login_results else None
        if isinstance(result, BaseException):
            raise result


class Clock:
    def __init__(self):
        self.t = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def __call__(self):
        return self.t

    def advance(self, **kw):
        self.t += timedelta(**kw)


def manager(client, clock=None, tracker=None):
    return AuthManager(client=client, now=clock or Clock(), tracker=tracker or RefusalTracker())


async def test_call_ok_sans_connexion():
    client = FakeClient()

    async def f():
        return 42

    assert await manager(client).call("t", f) == 42
    assert client.logins == 0


async def test_session_rejetee_reconnexion_puis_nouvel_essai():
    client = FakeClient()
    calls = []

    async def f():
        calls.append(1)
        if len(calls) == 1:
            raise NotAuthenticatedError("expirée")
        return "ok"

    m = manager(client)
    assert await m.call("t", f) == "ok"
    assert client.logins == 1 and len(calls) == 2
    assert m.journal[0].error == "NotAuthenticatedError"


async def test_session_rejetee_deux_fois_est_un_incident_passager_pas_un_refus():
    client = FakeClient()

    async def f():
        raise NotAuthenticatedError("expirée")

    with pytest.raises(ServiceUnavailable):
        await manager(client).call("t", f)


async def test_un_refus_isole_ne_demande_pas_de_nouveaux_identifiants():
    client = FakeClient([CozyTouchBadCredentialsError("invalid_grant")])
    m = manager(client)
    with pytest.raises(ServiceUnavailable):
        await m.login()
    assert m.tracker.count == 1


async def test_refus_repetes_sur_la_duree_demandent_de_nouveaux_identifiants():
    clock = Clock()
    client = FakeClient([CozyTouchBadCredentialsError("x")] * REFUSALS_BEFORE_REAUTH)
    m = manager(client, clock)
    for _ in range(REFUSALS_BEFORE_REAUTH - 1):
        with pytest.raises(ServiceUnavailable):
            await m.login()
        clock.advance(minutes=10)
    clock.advance(seconds=REFUSAL_WINDOW.total_seconds())
    with pytest.raises(CredentialsRefused):
        await m.login()


async def test_trois_refus_rapproches_ne_suffisent_pas():
    client = FakeClient([CozyTouchBadCredentialsError("x")] * 5)
    m = manager(client)
    for _ in range(5):
        with pytest.raises(ServiceUnavailable):
            await m.login()


async def test_une_connexion_reussie_remet_le_compteur_a_zero():
    tracker = RefusalTracker()
    client = FakeClient([CozyTouchBadCredentialsError("x"), None])
    m = manager(client, tracker=tracker)
    with pytest.raises(ServiceUnavailable):
        await m.login()
    await m.login()
    assert tracker.count == 0 and tracker.first_at is None


async def test_verification_des_identifiants_est_immediate():
    client = FakeClient([CozyTouchBadCredentialsError("x")])
    with pytest.raises(CredentialsRefused):
        await manager(client).check_credentials()


async def test_incidents_serveur_sont_passagers_avec_delai():
    client = FakeClient()

    async def limited():
        raise TooManyRequestsError("trop")

    async def maintenance():
        raise MaintenanceError("maintenance")

    with pytest.raises(ServiceUnavailable) as e1:
        await manager(client).call("t", limited)
    with pytest.raises(ServiceUnavailable) as e2:
        await manager(client).call("t", maintenance)
    assert e1.value.retry_after and e2.value.retry_after


async def test_erreur_de_commande_remonte_telle_quelle_sans_reconnexion():
    client = FakeClient()

    async def f():
        raise NoSuchDeviceError("inconnu")

    with pytest.raises(NoSuchDeviceError):
        await manager(client).call("t", f)
    assert client.logins == 0


async def test_journal_sans_secret_et_borne():
    client = FakeClient([CozyTouchBadCredentialsError("mdp=hunter2")] * 80)
    m = manager(client)
    for _ in range(80):
        with pytest.raises(ServiceUnavailable):
            await m.login()
    assert len(m.journal) == 50
