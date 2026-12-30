"""What the planner needs from a maps provider."""

from dataclasses import dataclass
from typing import Protocol

from ..domain.geo import Point
from ..domain.route import Route


@dataclass(frozen=True)
class PlaceSuggestion:
    id: str  # "latitude,longitude", so choosing a place needs no second lookup
    name: str
    detail: str


class MapsProvider(Protocol):
    def suggest(self, query: str) -> list[PlaceSuggestion]:
        """Places matching what the user has typed so far."""

    def routes(
        self, origin: Point, destination: Point, departure: float, load_lb: float
    ) -> list[Route]:
        """The provider's own route options, best first. Empty if there is no road."""

    def route_via(
        self, origin: Point, via: Point, destination: Point, departure: float, load_lb: float
    ) -> Route | None:
        """The best route passing through a point without stopping there."""
