from tests.helpers import make_summary
from trips.domain.ranking import Candidate, recommend

HOUR = 3600


def candidate(id: str, hours: float = 10, average: float = 0.0, **miles: float) -> Candidate:
    return Candidate(id, hours * HOUR, make_summary(average, **miles))


def test_fewest_severe_miles_comes_first():
    result = recommend(
        [
            candidate("fast", hours=8, severe=40),
            candidate("slow", hours=14, average=1.9, high=300, severe=10),
        ]
    )
    assert result.recommended == "slow"
    assert result.decided_by == "severe_miles"


def test_then_fewest_high_miles():
    result = recommend(
        [
            candidate("a", hours=8, severe=10, high=60),
            candidate("b", hours=9, severe=10, high=20),
        ]
    )
    assert (result.recommended, result.decided_by) == ("b", "high_miles")


def test_then_lowest_average_risk():
    result = recommend([candidate("a", hours=8, average=0.8), candidate("b", hours=9, average=0.3)])
    assert (result.recommended, result.decided_by) == ("b", "average_risk")


def test_then_shortest_travel_time():
    result = recommend([candidate("a", hours=9), candidate("b", hours=8)])
    assert (result.recommended, result.decided_by) == ("b", "minutes")


def test_risk_differences_too_small_to_show_leave_it_to_travel_time():
    result = recommend(
        [
            candidate("quicker", hours=8, average=0.302),
            candidate("longer", hours=11, average=0.298),
        ]
    )
    assert (result.recommended, result.decided_by) == ("quicker", "minutes")


def test_no_travel_ranks_below_any_amount_of_severe():
    """Followed literally, the brief would pick this route for its 0 Severe miles."""
    result = recommend(
        [
            candidate("no-travel", hours=8, no_travel=30),
            candidate("severe", hours=12, average=3, severe=500),
        ]
    )
    assert result.ranking == ["severe", "no-travel"]
    assert result.recommended == "severe"
    assert result.decided_by == "no_travel_miles"


def test_nothing_is_recommended_when_every_route_has_no_travel():
    result = recommend([candidate("a", no_travel=0.2), candidate("b", no_travel=50)])
    assert result.recommended is None
    assert result.ranking == ["a", "b"]


def test_identical_routes_have_no_deciding_criterion():
    assert recommend([candidate("a"), candidate("b")]).decided_by is None


def test_single_route():
    result = recommend([candidate("a")])
    assert (result.recommended, result.decided_by) == ("a", None)
