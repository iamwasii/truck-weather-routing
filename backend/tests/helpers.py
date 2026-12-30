from trips.domain.checkpoints import RiskSummary
from trips.domain.forecast import CellForecast
from trips.domain.geo import Point
from trips.domain.risk import RiskLevel
from trips.domain.route import Route, Step


def encode_polyline(points: list[tuple[float, float]]) -> str:
    out, previous = [], (0, 0)
    for lat, lng in points:
        current = (round(lat * 1e5), round(lng * 1e5))
        for new, old in zip(current, previous):
            value = (new - old) << 1
            value = ~value if value < 0 else value
            while value >= 0x20:
                out.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            out.append(chr(value + 63))
        previous = current
    return "".join(out)


def make_route(
    path: list[tuple[float, float]] | None = None,
    miles: float = 100,
    mph: float = 50,
    name: str = "I-80",
) -> Route:
    path = path or [(40.0, -100.0), (40.0, -98.0)]
    return Route.for_truck(name, encode_polyline(path), [Step(miles, miles / mph * 3600)])


def make_forecast(start: int = 0, hours: int = 100, **series) -> CellForecast:
    calm = {"wind_mph": 5.0, "gust_mph": 8.0, "rain_in": 0.0, "snow_in": 0.0}
    rows = {
        name: value if isinstance(value, list) else [value] * hours
        for name, value in (calm | series).items()
    }
    return CellForecast(timezone="America/Chicago", start=start, **rows)


def make_summary(average: float = 0.0, **miles: float) -> RiskSummary:
    by_level = {level: miles.get(level.key, 0.0) for level in RiskLevel}
    worst = max((level for level, m in by_level.items() if m), default=RiskLevel.LOW)
    return RiskSummary(miles=by_level, average=average, worst=worst)


class FakeMaps:
    """A maps provider with canned routes. `via` answers detour requests."""

    def __init__(self, native: list[Route], via=lambda point: None):
        self.native, self.via, self.via_calls = native, via, []

    def suggest(self, query, session):
        return []

    def locate(self, place_id, session):
        lat, lng = place_id.split(",")
        return Point(float(lat), float(lng))

    def routes(self, origin, destination, departure):
        return self.native

    def route_via(self, origin, via, destination, departure):
        self.via_calls.append(via)
        return self.via(via)
