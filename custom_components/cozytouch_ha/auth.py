"""Authentification et reconnexion, sans dépendance à Home Assistant.

C'est la raison d'être de cette intégration : l'intégration Overkiz officielle demande de ressaisir ses identifiants
au premier refus d'authentification, même passager. Ici :

- une session expirée ou rejetée se reconnecte toute seule (une seule connexion à la fois, jamais en boucle) ;
- un refus d'identifiants n'est considéré comme réel qu'après plusieurs refus étalés dans le temps : un incident
  côté Atlantic (maintenance, jeton à renouveler, limite de débit) ne déclenche pas de demande de mot de passe ;
- chaque incident est daté dans un journal (visible dans les diagnostics), pour savoir ce qui s'est vraiment passé.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, TypeVar

from aiohttp import ClientError
from pyoverkiz.exceptions import (
    BadCredentialsError,
    BaseOverkizError,
    CozyTouchServiceError,
    MaintenanceError,
    NotAuthenticatedError,
    ServiceUnavailableError,
    TooManyAttemptsBannedError,
    TooManyConcurrentRequestsError,
    TooManyRequestsError,
)

T = TypeVar("T")

REFUSALS_BEFORE_REAUTH = 3  # refus de connexion consécutifs...
REFUSAL_WINDOW = timedelta(hours=1)  # ...étalés sur au moins cette durée, avant de demander de nouveaux identifiants
JOURNAL_SIZE = 50
DEFAULT_RETRY_AFTER = 300.0  # secondes avant un nouvel essai quand le service est indisponible


class CredentialsRefused(Exception):
    """Les identifiants sont refusés de façon répétée : il faut en demander de nouveaux."""


class ServiceUnavailable(Exception):
    """Incident passager (réseau, maintenance, limite de débit, refus isolé) : réessayer plus tard."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


@dataclass
class RefusalTracker:
    """Compte les refus de connexion ; partagé entre les rechargements de l'entrée de configuration."""

    count: int = 0
    first_at: datetime | None = None

    def reset(self) -> None:
        self.count = 0
        self.first_at = None


@dataclass(frozen=True)
class JournalEntry:
    at: str
    step: str
    error: str
    detail: str


@dataclass
class AuthManager:
    """Enveloppe un `OverkizClient` : reconnexion, classement des erreurs, journal."""

    client: Any
    tracker: RefusalTracker = field(default_factory=RefusalTracker)
    now: Callable[[], datetime] = lambda: datetime.now(timezone.utc)
    journal: deque[JournalEntry] = field(default_factory=lambda: deque(maxlen=JOURNAL_SIZE))
    last_login: datetime | None = None
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    # ------------------------------------------------------------------ journal

    def _note(self, step: str, exc: BaseException) -> None:
        # Jamais de mot de passe ni de jeton : seulement le type d'erreur et son message court.
        self.journal.append(
            JournalEntry(self.now().isoformat(timespec="seconds"), step, type(exc).__name__, str(exc)[:200])
        )

    # ------------------------------------------------------------------ connexion

    async def login(self, *, register_event_listener: bool = True) -> None:
        """Se connecte. Lève `CredentialsRefused` (refus répété) ou `ServiceUnavailable`."""
        async with self._lock:
            await self._login_locked(register_event_listener)

    async def _login_locked(self, register_event_listener: bool) -> None:
        try:
            await self.client.login(register_event_listener=register_event_listener)
        except BadCredentialsError as exc:
            self._note("login", exc)
            now = self.now()
            self.tracker.count += 1
            self.tracker.first_at = self.tracker.first_at or now
            if self.tracker.count >= REFUSALS_BEFORE_REAUTH and now - self.tracker.first_at >= REFUSAL_WINDOW:
                raise CredentialsRefused(str(exc)) from exc
            raise ServiceUnavailable(
                f"Connexion refusée ({self.tracker.count} fois), nouvel essai plus tard.", DEFAULT_RETRY_AFTER
            ) from exc
        except BaseException as exc:
            if isinstance(exc, (asyncio.CancelledError, KeyboardInterrupt)):
                raise
            self._note("login", exc)
            raise self._transient(exc) from exc
        self.tracker.reset()
        self.last_login = self.now()

    async def check_credentials(self) -> None:
        """Connexion d'essai (assistant de configuration) : un refus est immédiat, sans délai de grâce."""
        async with self._lock:
            try:
                await self.client.login(register_event_listener=False)
            except BadCredentialsError as exc:
                self._note("login", exc)
                raise CredentialsRefused(str(exc)) from exc
            except BaseException as exc:
                if isinstance(exc, (asyncio.CancelledError, KeyboardInterrupt)):
                    raise
                self._note("login", exc)
                raise self._transient(exc) from exc
        self.tracker.reset()
        self.last_login = self.now()

    # ------------------------------------------------------------------ appels

    async def call(self, step: str, func: Callable[[], Awaitable[T]]) -> T:
        """Exécute un appel API ; se reconnecte une fois si la session est rejetée."""
        try:
            return await func()
        except NotAuthenticatedError as exc:
            self._note(step, exc)
        except BaseOverkizError as exc:
            if self._is_transient(exc):
                self._note(step, exc)
                raise self._transient(exc) from exc
            raise  # erreur de commande (refus du radiateur...) : à l'appelant
        except (TimeoutError, ClientError) as exc:
            self._note(step, exc)
            raise self._transient(exc) from exc

        # Session rejetée : une reconnexion, puis un seul nouvel essai.
        await self.login()
        try:
            return await func()
        except NotAuthenticatedError as exc:
            self._note(step, exc)
            raise ServiceUnavailable("Session rejetée juste après la reconnexion.", DEFAULT_RETRY_AFTER) from exc
        except BaseOverkizError as exc:
            if self._is_transient(exc):
                self._note(step, exc)
                raise self._transient(exc) from exc
            raise
        except (TimeoutError, ClientError) as exc:
            self._note(step, exc)
            raise self._transient(exc) from exc

    # ------------------------------------------------------------------ classement

    @staticmethod
    def _is_transient(exc: BaseException) -> bool:
        return isinstance(
            exc,
            (
                TooManyRequestsError,
                TooManyConcurrentRequestsError,
                TooManyAttemptsBannedError,
                MaintenanceError,
                ServiceUnavailableError,
                CozyTouchServiceError,
            ),
        )

    @staticmethod
    def _transient(exc: BaseException) -> ServiceUnavailable:
        if isinstance(exc, TooManyAttemptsBannedError):
            return ServiceUnavailable("Trop de tentatives de connexion : compte bloqué temporairement.", 1800.0)
        if isinstance(exc, (TooManyRequestsError, TooManyConcurrentRequestsError)):
            return ServiceUnavailable("Trop de requêtes, nouvel essai plus tard.", DEFAULT_RETRY_AFTER)
        if isinstance(exc, MaintenanceError):
            return ServiceUnavailable("Serveur en maintenance.", 600.0)
        return ServiceUnavailable(f"{type(exc).__name__} : {str(exc)[:120]}", DEFAULT_RETRY_AFTER)
