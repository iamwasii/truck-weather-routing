import pytest

from tests.helpers import FakeMaps, make_route
from trips.domain.geo import Point
from trips.route_options import MAX_DETOUR_REQUESTS, distinct_share, find_route_options

ORIGIN, DESTINATION = Point(41.88, -87.63), Point(39.74, -104.99)  # Chicago to Denver


def bent_route(lat: float, miles: float = 1000, mph: float = 60):
    """Chicago to Denver by way of a point at the given latitude."""
    return make_route([ORIGIN, (lat, -96.0), DESTINATION], miles=miles, mph=mph, name=str(lat))


def find(provider):
    return find_route_options(provider, ORIGIN, DESTINATION, departure=0)


def test_uses_the_providers_routes_when_there_are_three():
    maps = FakeMaps([bent_route(41), bent_route(39), bent_route(43)])
    assert len(find(maps)) == 3
    assert maps.via_calls == []


def test_fills_up_to_three_with_detours():
    maps = FakeMaps([bent_route(41)], via=lambda p: bent_route(p.lat, miles=1100))
    routes = find(maps)
    assert len(routes) == 3
    for i, route in enumerate(routes):
        assert all(distinct_share(route, other) >= 0.15 for other in routes[:i])


def test_rejects_detours_that_are_too_slow():
    maps = FakeMaps([bent_route(41)], via=lambda p: bent_route(p.lat, miles=1000, mph=35))
    assert len(find(maps)) == 1
    assert 0 < len(maps.via_calls) <= MAX_DETOUR_REQUESTS


def test_rejects_near_duplicates():
    maps = FakeMaps([bent_route(41)], via=lambda p: bent_route(41.001))
    assert len(find(maps)) == 1


def test_a_detour_with_no_road_is_skipped():
    assert len(find(FakeMaps([bent_route(41)]))) == 1


def test_no_road_at_all():
    maps = FakeMaps([])
    assert find(maps) == []
    assert maps.via_calls == []


def test_routes_come_back_fastest_first():
    maps = FakeMaps(
        [bent_route(41, miles=1200), bent_route(39, miles=1000), bent_route(43, miles=1100)]
    )
    assert [r.name for r in find(maps)] == ["39", "43", "41"]


def test_short_trips_use_side_detours():
    chicago, milwaukee = Point(41.8781, -87.6298), Point(43.0389, -87.9065)
    maps = FakeMaps([make_route([chicago, milwaukee], miles=92)])
    find_route_options(maps, chicago, milwaukee, departure=0)
    west, east = maps.via_calls[:2]
    assert west.lng != pytest.approx(east.lng, abs=0.1)
    assert all(42 < p.lat < 43 for p in maps.via_calls)
