import pytest

from tests.helpers import FakeMaps, make_route
from trips.domain.geo import Point
from trips.errors import UpstreamError
from trips.route_options import MAX_DETOUR_REQUESTS, distinct_share, find_route_options

ORIGIN, DESTINATION = Point(41.88, -87.63), Point(39.74, -104.99)  # Chicago to Denver


def bent_route(lat: float, miles: float = 1000, mph: float = 60):
    """Chicago to Denver by way of a point at the given latitude."""
    return make_route([ORIGIN, (lat, -96.0), DESTINATION], miles=miles, mph=mph, name=str(lat))


def find(provider):
    return find_route_options(provider, ORIGIN, DESTINATION, departure=0, load_lb=0)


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
    maps = FakeMaps([bent_route(41)], via=lambda p: bent_route(p.lat, miles=1000, mph=25))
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
    find_route_options(maps, chicago, milwaukee, departure=0, load_lb=0)
    west, east = maps.via_calls[:2]
    assert west.lng != pytest.approx(east.lng, abs=0.1)
    assert all(42 < p.lat < 43 for p in maps.via_calls)


def test_never_offers_a_drive_up_a_side_road_and_back():
    def dead_end(via):
        junction = (via.lat - 0.1, via.lng)
        return make_route([ORIGIN, junction, via, junction, DESTINATION], miles=1100, mph=60)

    maps = FakeMaps([bent_route(41)], via=dead_end)
    assert len(find(maps)) == 1
    assert maps.via_calls


def test_a_detour_may_turn_a_corner_at_its_via_point():
    corner = Point(41.0, -96.0)
    route = make_route([ORIGIN, corner, DESTINATION], miles=1100)
    assert route.turn_back_start() is None


def test_a_side_road_detour_is_retried_from_its_junction():
    junction = Point(43.0, -96.0)

    def answer(via):
        if abs(via.lat - junction.lat) < 0.05:
            return make_route([ORIGIN, junction, DESTINATION], miles=1100)
        end = Point(43.4, -96.0)
        return make_route([ORIGIN, junction, end, junction, DESTINATION], miles=1150)

    maps = FakeMaps([bent_route(41)], via=answer)
    assert len(find(maps)) == 2


def test_a_failed_detour_does_not_fail_the_trip():
    def fail(via):
        raise UpstreamError("The routing service couldn't answer this request.")

    assert len(find(FakeMaps([bent_route(41)], via=fail))) == 1


def test_near_identical_suggestions_give_way_to_a_real_alternative():
    twins = [bent_route(41), bent_route(41.001), bent_route(39)]
    maps = FakeMaps(twins, via=lambda p: bent_route(37, miles=1100))
    assert [r.name for r in find(maps)] == ["41", "39", "37"]
    # The same road twice is not a third option, however short of routes we are.
    assert len(find(FakeMaps(twins))) == 2


def test_a_slightly_different_route_is_used_when_nothing_better_exists():
    def mostly_the_same(via):
        return make_route([ORIGIN, (41, -96.0), (39.94, -103.6), (40.1, -104.3), DESTINATION], 1050)

    maps = FakeMaps([bent_route(41)], via=mostly_the_same)
    routes = find(maps)
    assert len(routes) == 2
    assert 0.04 <= distinct_share(routes[1], routes[0]) < 0.15


def test_a_slower_route_is_used_when_nothing_better_exists():
    maps = FakeMaps([bent_route(41), bent_route(37, mph=33), bent_route(43, mph=25)])
    assert [r.name for r in find(maps)] == ["41", "37"]  # 1.8 times as long, but not 2.4
    assert maps.via_calls  # Only after looking for something faster
