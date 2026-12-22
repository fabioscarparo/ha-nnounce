"""Where the broadcast intercom goes: chosen in the card, used when it is opened."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import NamedTuple

from homeassistant.components.websocket_api import ActiveConnection

from .const import ROUTE_TTL


class RouteOwner(NamedTuple):
    """Who chose a route: the user, and the login of the app or browser."""

    user_id: str
    token_id: str | None

    @classmethod
    def of(cls, connection: ActiveConnection) -> RouteOwner:
        """Return who is behind a connection."""
        return cls(connection.user.id, connection.refresh_token_id)


@dataclass(frozen=True)
class Route:
    """Where the messages of one session of the broadcast intercom go."""

    targets: list[str]
    volume: float | None
    chime: str | None


class Routes:
    """The routes chosen and not used yet, one per app or browser.

    Everyone opens the same broadcast camera, so what a person chose must not
    change where the message of someone else goes.
    """

    def __init__(self) -> None:
        """Initialize."""
        self._routes: dict[RouteOwner, tuple[Route, float]] = {}

    def put(self, owner: RouteOwner, route: Route) -> None:
        """Keep a route for the intercom this person opens next."""
        self._drop_expired()
        self._routes.pop(owner, None)
        self._routes[owner] = (route, time.monotonic() + ROUTE_TTL)

    def take(self, owner: RouteOwner) -> Route | None:
        """Return the route of the intercom this person opens now, once.

        The app may open the intercom with a login other than the one of the
        card: then the last choice of the same user counts.
        """
        self._drop_expired()
        if owner not in self._routes:
            same_user = [key for key in self._routes if key.user_id == owner.user_id]
            if not same_user:
                return None
            owner = same_user[-1]
        route, _expires = self._routes.pop(owner)
        return route

    def _drop_expired(self) -> None:
        now = time.monotonic()
        self._routes = {
            owner: item for owner, item in self._routes.items() if item[1] > now
        }
