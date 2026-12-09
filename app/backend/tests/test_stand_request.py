"""The AI module on its own: no database, no HTTP.

Three kinds of check: the six requests of the Milestone 2 prototype give the same results, random
scenarios on the 84 real stands match a deliberately simple oracle, and the generic engine solves
classic problems with known answers (so it works beyond the one-variable case the app uses).
"""

import itertools
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app.stand_request import CSP, Constraint, alternatives, backtracking_search, verify

from .first_fit_oracle import first_fit
from .scenarios import random_request, random_snapshot

M2 = json.loads((Path(__file__).parent / "fixtures" / "m2_database.json").read_text(encoding="utf-8"))


def _m2_db() -> dict:
    """The M2 database.json in the shape the integrated module receives. M2 identified an ANA removal
    by flight; the application identifies it by aircraft registration."""
    return {
        **M2,
        "stands": {s["id"]: s for s in M2["stands"]},
        "ana_removals": [{"registration": r["flight"], "stand": r["stand"]} for r in M2["ana_removals"]],
    }


# The first three alternatives printed in the Milestone 2 report, table 2.6.
M2_ALTERNATIVES = {
    "TP1000": [],
    "TP1234": ["105", "106", "107"],
    "TP0001": ["146", "204", "207"],
    "TP7777": ["105", "107", "221"],
    "TP5678": ["126", "209", "221"],
    "TP4040": ["221", "416", "421"],
}


@pytest.mark.parametrize("m2", M2["requests"], ids=lambda r: r["flight"])
def test_m2_requests_give_the_same_results_after_integration(m2):
    db = _m2_db()
    request = {**m2, "registration": m2["flight"]}
    approved, violated = verify(request, db)
    assert approved == (m2["expected"] == "APPROVED")
    assert violated == m2["expected_rules"]
    proposed = [] if approved else alternatives(request, db)
    assert proposed[:3] == M2_ALTERNATIVES[m2["flight"]]


def test_alternatives_match_the_first_fit_oracle():
    rng = random.Random(2026)
    for case in range(300):
        db = random_snapshot(rng, rng.choice([0, 20, 80, 250]))
        request = random_request(rng, db)
        assert alternatives(request, db) == first_fit(request, db), f"case {case}"


def test_verify_agrees_with_the_oracle():
    rng = random.Random(7)
    for case in range(300):
        db = random_snapshot(rng, rng.choice([0, 40, 250]))
        request = random_request(rng, db)
        every_valid = first_fit({**request, "stand": None}, db, limit=len(db["stands"]))
        approved, violated = verify(request, db)
        assert approved == (request["stand"] in every_valid) == (violated == []), f"case {case}"


def test_stand_is_free_again_exactly_after_the_turnaround():
    db = {
        "turnaround_minutes": 30,
        "aircraft": {"A320": 35.8},
        "stands": {"1": {"apron": "A", "max_wingspan_m": 36}},
        "reservations": [{"stand": "1", "start": "2030-01-01T08:00", "end": "2030-01-01T10:00"}],
        "ana_removals": [],
    }
    request = {"registration": "CS-TNP", "aircraft": "A320", "stand": "1", "end": "2030-01-01T13:00"}
    start = datetime(2030, 1, 1, 10, 30)
    assert verify({**request, "start": start.isoformat()}, db) == (True, [])
    too_early = (start - timedelta(minutes=1)).isoformat()
    assert verify({**request, "start": too_early}, db) == (False, ["OCCUPIED"])


def test_aircraft_larger_than_every_stand_gets_no_proposal():
    db = random_snapshot(random.Random(1), 0)
    db["aircraft"]["HUGE"] = 90.0
    request = {**random_request(random.Random(1), db), "aircraft": "HUGE"}
    assert alternatives(request, db) == []


def test_module_is_deterministic():
    rng = random.Random(5)
    db = random_snapshot(rng, 100)
    request = random_request(rng, db)
    assert alternatives(request, db) == alternatives(request, db)


# --- the engine on problems with several variables ---


def _queens(n: int) -> CSP:
    names = [f"q{r}" for r in range(n)]
    constraints = [
        Constraint(
            (names[a], names[b]),
            lambda s, x=names[a], y=names[b], d=b - a: s[x] != s[y] and abs(s[x] - s[y]) != d,
        )
        for a, b in itertools.combinations(range(n), 2)
    ]
    return CSP(names, {q: list(range(n)) for q in names}, constraints)


@pytest.mark.parametrize("n,expected", [(2, 0), (3, 0), (4, 2), (5, 10), (6, 4), (8, 92)])
def test_engine_finds_every_n_queens_solution(n, expected):
    assert len(backtracking_search(_queens(n), limit=10**6)) == expected
