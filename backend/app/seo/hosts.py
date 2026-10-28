"""Which part of the installation a request came to, and where each part is.

With hosts of their own (APP_BASE_DOMAIN), the domain itself has the front page, app. has
learning, and admin. and dev. are for the team, never for search engines. At one address
(a developer's machine, a single-host server) the front page and learning share it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.core.config import Settings

Part = Literal["front", "app", "team", "single"]


@dataclass(frozen=True)
class Place:
    part: Part
    # Where the front page and learning are, without a trailing slash.
    front_url: str
    app_url: str

    @property
    def has_front(self) -> bool:
        return self.part in ("front", "single")

    @property
    def has_app(self) -> bool:
        return self.part in ("app", "single")

    @property
    def for_search(self) -> bool:
        """Whether anything at this host is for search engines and counters."""
        return self.part != "team"

    @property
    def own_url(self) -> str:
        return self.app_url if self.part == "app" else self.front_url


def place_of(host: str | None, settings: Settings) -> Place:
    front = settings.public_url.rstrip("/")
    app = settings.host_url("app")
    domain = settings.base_domain
    if not domain:
        return Place("single", front, app)
    name = (host or "").split(":")[0].lower()
    if name == domain:
        return Place("front", front, app)
    if name == f"app.{domain}":
        return Place("app", front, app)
    # admin., dev., and any name that is none of ours.
    return Place("team", front, app)
