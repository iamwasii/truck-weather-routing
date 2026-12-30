"""What the planner needs from a maps provider."""

from dataclasses import dataclass
from typing import Protocol

from ..domain.geo import Point
from ..domain.route import Route


@dataclass(frozen=True)
class PlaceSuggestion:
    id: str
    name: str
    detail: str


class MapsProvider(Protocol):
    def suggest(self, query: str, session: str) -> list[PlaceSuggestion]:
        """Places matching what the user has typed so far."""

    def locate(self, place_id: str, session: str) -> Point:
        """Coordinates of a suggested place. Raises LookupError for an unknown id."""

    def routes(self, origin: Point, destination: Point, departure: float) -> list[Route]:
        """The provider's own route options, best first. Empty if there is no road."""

    def route_via(
        self, origin: Point, via: Point, destination: Point, departure: float
    ) -> Route | None:
        """The best route passing through a point without stopping there."""
