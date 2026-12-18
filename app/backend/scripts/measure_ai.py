"""Measures the AI module: response times and quality of the suggestions in changing situations.

Run from app/backend:
    .venv/Scripts/python scripts/measure_ai.py            module + HTTP (needs the full stack up)
    .venv/Scripts/python scripts/measure_ai.py --no-http  module only, nothing else needed

Writes 06_Dados_Investigacao/medicoes/medicoes.json and prints a summary. Scenarios are seeded, so
the quality numbers repeat exactly; the times depend on the machine. All traffic is synthetic.
"""

import json
import os
import platform
import random
import statistics
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app import stand_request  # noqa: E402
from app.config import ROOT, get_settings  # noqa: E402
from tests.first_fit_oracle import first_fit  # noqa: E402
from tests.scenarios import AIRCRAFT, DAY, random_request, random_snapshot  # noqa: E402

OUT = ROOT.parent / "06_Dados_Investigacao" / "medicoes" / "medicoes.json"
URL = "https://localhost:8443"
WIDE = 47.0  # wingspan from which an aircraft is counted as large


def stats(samples_ms: list[float]) -> dict:
    ordered = sorted(samples_ms)
    return {
        "n": len(ordered),
        "median_ms": round(statistics.median(ordered), 3),
        "p95_ms": round(ordered[int(0.95 * (len(ordered) - 1))], 3),
        "max_ms": round(ordered[-1], 3),
    }


def timed(function, repeat: int) -> list[float]:
    samples = []
    for _ in range(repeat):
        t0 = time.perf_counter()
        function()
        samples.append((time.perf_counter() - t0) * 1000)
    return samples


def empty_db() -> dict:
    return random_snapshot(random.Random(0), 0, removals=0)


def request_for(stand: str, aircraft: str, registration: str = "CS-TNP", hour: int = 10) -> dict:
    start = DAY + timedelta(hours=hour)
    return {
        "registration": registration,
        "aircraft": aircraft,
        "stand": stand,
        "start": start.isoformat(),
        "end": (start + timedelta(hours=1)).isoformat(),
    }


def book(db: dict, request: dict, stand: str) -> None:
    db["reservations"].append({"stand": stand, "start": request["start"], "end": request["end"]})


def fits(db: dict, aircraft: str) -> list[str]:
    return [i for i, s in db["stands"].items() if s["max_wingspan_m"] >= db["aircraft"][aircraft]]


def count_checks(request: dict, db: dict) -> int:
    """How many stands the search tests before it has its answers."""
    original, calls = stand_request.violated_rules, []
    stand_request.violated_rules = lambda *a: calls.append(1) or original(*a)
    try:
        stand_request.alternatives(request, db)
    finally:
        stand_request.violated_rules = original
    return len(calls)


# --- module: time ---


def module_times() -> list[dict]:
    rows = []
    request = request_for("105", "A320")
    for percent in (0, 25, 50, 75, 100):
        db = empty_db()
        taken = round(len(db["stands"]) * percent / 100)
        for stand in random.Random(percent).sample(list(db["stands"]), taken):
            book(db, request, stand)
        rows.append(
            {
                "occupied_percent": percent,
                "reservations": len(db["reservations"]),
                "proposals": len(stand_request.alternatives(request, db)),
                "stands_tested": count_checks(request, db),
                "verify": stats(timed(lambda db=db: stand_request.verify(request, db), 2000)),
                "alternatives": stats(timed(lambda db=db: stand_request.alternatives(request, db), 1000)),
            }
        )
    return rows


# --- module: quality in changing situations ---


def fill_up(wanted: str, aircraft: str) -> dict:
    """One aircraft after another asks for the same stand and hour and takes the first proposal."""
    db = empty_db()
    request = request_for(wanted, aircraft)
    given, offered = [], []
    while True:
        approved, _ = stand_request.verify(request, db)
        if approved:
            stand = wanted
        else:
            proposals = stand_request.alternatives(request, db)
            assert proposals == first_fit(request, db)
            offered.append(len(proposals))
            if not proposals:
                break
            stand = proposals[0]
        assert stand not in {r["stand"] for r in db["reservations"]}
        book(db, request, stand)
        given.append(stand)
    return {
        "wanted": wanted,
        "aircraft": aircraft,
        "stands_that_fit": len(fits(db, aircraft)),
        "aircraft_placed": len(given),
        "first_ten": given[:10],
        "same_apron_available": sum(
            db["stands"][i]["apron"] == db["stands"][wanted]["apron"] for i in fits(db, aircraft)
        ),
        "fewer_than_five_offered_from_arrival": next((n + 2 for n, k in enumerate(offered) if k < 5), None),
    }


def ana_removals(rounds: int = 20) -> dict:
    """ANA keeps removing the stand the aircraft was given; it must never be offered again."""
    db = empty_db()
    request = request_for("105", "A320")
    removed: list[str] = []
    stand = "105"
    for _ in range(rounds):
        db["ana_removals"].append({"registration": "CS-TNP", "stand": stand})
        removed.append(stand)
        approved, violated = stand_request.verify({**request, "stand": stand}, db)
        assert not approved and violated == ["REMOVED_BY_ANA"]
        proposals = stand_request.alternatives(request, db)
        assert proposals and not set(proposals) & set(removed)
        stand = proposals[0]
    other = stand_request.verify(request_for("105", "A320", "CS-OTHER"), db)
    return {"rounds": rounds, "removed_in_order": removed, "other_aircraft_still_allowed_on_105": other[0]}


def no_stand_left() -> dict:
    db = empty_db()
    request = request_for("204", "B77W")
    big = fits(db, "B77W")
    for stand in big:
        book(db, request, stand)
    approved, violated = stand_request.verify(request, db)
    return {
        "aircraft": "B77W",
        "stands_that_fit": big,
        "approved": approved,
        "violated": violated,
        "proposals": stand_request.alternatives(request, db),
        "stands_tested": count_checks(request, db),
    }


def random_scenarios(n: int = 2000) -> dict:
    rng = random.Random(2026)
    agree = valid = total = same_apron_first = with_proposal = 0
    sizes = {}
    for _ in range(n):
        db = random_snapshot(rng, rng.choice([0, 50, 150, 300, 600]))
        request = random_request(rng, db)
        proposals = stand_request.alternatives(request, db)
        agree += proposals == first_fit(request, db)
        for stand in proposals:
            total += 1
            valid += not stand_request.violated_rules(stand, request, db)
        sizes[len(proposals)] = sizes.get(len(proposals), 0) + 1
        if proposals:
            with_proposal += 1
            same_apron_first += db["stands"][proposals[0]]["apron"] == db["stands"][request["stand"]]["apron"]
    return {
        "scenarios": n,
        "same_answer_as_oracle": agree,
        "proposals_checked": total,
        "proposals_valid": valid,
        "number_of_proposals": dict(sorted(sizes.items())),
        "first_proposal_in_wanted_apron_percent": round(100 * same_apron_first / with_proposal, 1),
    }


def _order(policy: str, request: dict, db: dict) -> list[str]:
    """The proposals of the module, or of a simpler ordering, to compare them."""
    if policy == "module":
        return stand_request.alternatives(request, db)
    stands = db["stands"]
    if policy == "first_free":
        ordered = sorted(stands)
    else:  # tightest_fit: wingspan first, apron second
        apron = stands[request["stand"]]["apron"]
        ordered = sorted(stands, key=lambda i: (stands[i]["max_wingspan_m"], stands[i]["apron"] != apron, i))
    for stand in ordered:
        if stand != request["stand"] and stand_request.valid_stand(stand, request, db):
            return [stand]
    return []


def one_day(policy: str, flights: int, seed: int) -> dict:
    """Flights are requested in random order for one day; a refused one takes the first proposal."""
    rng = random.Random(seed)
    db = empty_db()
    names = list(AIRCRAFT)
    large = [a for a in names if AIRCRAFT[a] >= WIDE]
    small = [a for a in names if AIRCRAFT[a] < WIDE]
    out = dict.fromkeys(
        ["refused_first", "moved_same_apron", "without_stand", "large", "large_without_stand", "waste"], 0
    )
    for n in range(flights):
        aircraft = rng.choice(large if rng.random() < 0.2 else small)  # synthetic mix: 20% large
        wanted = rng.choice(fits(db, aircraft))
        start = DAY + timedelta(minutes=rng.randrange(0, 22 * 60, 15))
        request = {
            "registration": f"CS-{n:04d}",
            "aircraft": aircraft,
            "stand": wanted,
            "start": start.isoformat(),
            "end": (start + timedelta(minutes=rng.choice([60, 90, 120, 180]))).isoformat(),
        }
        is_large = AIRCRAFT[aircraft] >= WIDE
        out["large"] += is_large
        stand = wanted
        if not stand_request.verify(request, db)[0]:
            out["refused_first"] += 1
            proposals = _order(policy, request, db)
            if not proposals:
                out["without_stand"] += 1
                out["large_without_stand"] += is_large
                continue
            stand = proposals[0]
            out["moved_same_apron"] += db["stands"][stand]["apron"] == db["stands"][wanted]["apron"]
            # A small aircraft sent to a large stand while a tight one was free.
            if not is_large and db["stands"][stand]["max_wingspan_m"] >= WIDE:
                out["waste"] += any(
                    db["stands"][i]["max_wingspan_m"] < WIDE and stand_request.valid_stand(i, request, db)
                    for i in db["stands"]
                )
        book(db, request, stand)
    return out


def policies(days: int = 100) -> list[dict]:
    rows = []
    for flights in (200, 350, 500):
        for policy in ("module", "tightest_fit", "first_free"):
            total: dict[str, int] = {}
            for day in range(days):
                for key, value in one_day(policy, flights, seed=day).items():
                    total[key] = total.get(key, 0) + value
            moved = total["refused_first"] - total["without_stand"]
            rows.append(
                {
                    "flights_per_day": flights,
                    "policy": policy,
                    "days": days,
                    "refused_first_per_day": round(total["refused_first"] / days, 1),
                    "without_stand_per_day": round(total["without_stand"] / days, 2),
                    "large_without_stand_percent": round(
                        100 * total["large_without_stand"] / total["large"], 2
                    ),
                    "moved_within_apron_percent": round(100 * total["moved_same_apron"] / moved, 1),
                    "small_on_large_stand_percent": round(100 * total["waste"] / moved, 1),
                }
            )
    return rows


# --- the whole path: nginx, a backend, the cluster ---


def _clear_http_data() -> None:
    password = get_settings().db_root_password
    sql = (
        "DELETE b FROM stand_block b JOIN reservation r ON r.id = b.reservation_id "
        "WHERE r.starts_at >= '2035-01-01' AND r.starts_at < '2037-01-01'; "
        "DELETE FROM reservation WHERE starts_at >= '2035-01-01' AND starts_at < '2037-01-01';"
    )
    subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "-e",
            "MYSQL_PWD",
            "galera1",
            "mariadb",
            "-uroot",
            "pistas",
            "-e",
            sql,
        ],
        cwd=ROOT,
        env={**os.environ, "MYSQL_PWD": password},
        check=True,
        capture_output=True,
    )


def http_times(repeat: int = 100) -> list[dict]:
    import httpx

    _clear_http_data()
    # verify=False: self-signed development certificate on localhost.
    with httpx.Client(base_url=URL, verify=False, timeout=30) as http:
        r = http.post("/api/auth/login", json={"username": "tap", "password": get_settings().seed_password})
        r.raise_for_status()
        http.headers["Authorization"] = f"Bearer {r.json()['token']}"

        def send(day: datetime, stand: str, aircraft: str, registration: str = "CS-TNP"):
            return http.post(
                "/api/reservations",
                json={
                    "requestId": str(uuid.uuid4()),
                    "standId": stand,
                    "registration": registration,
                    "flightNumber": "TP100",
                    "origin": "LEMD",
                    "aircraftType": aircraft,
                    "start": day.isoformat(),
                    "end": (day + timedelta(hours=1)).isoformat(),
                    "handler": None,
                },
            )

        def measure(label: str, call, expected: int, proposals: int | None) -> dict:
            samples = []
            for i in range(repeat):
                t0 = time.perf_counter()
                response = call(i)
                samples.append((time.perf_counter() - t0) * 1000)
                assert response.status_code == expected, (label, response.status_code, response.text)
                if proposals is not None:
                    assert len(response.json()["alternatives"]) == proposals, (label, response.text)
            return {"case": label, **stats(samples)}

        base = datetime(2035, 1, 1, 10, tzinfo=UTC)
        rows = [measure("approved", lambda i: send(base + timedelta(days=i), "105", "A320"), 201, None)]

        quiet = datetime(2036, 1, 1, 10, tzinfo=UTC)
        assert send(quiet, "105", "A320").status_code == 201
        rows.append(measure("refused, airport almost empty", lambda i: send(quiet, "105", "A320"), 409, 5))

        busy = datetime(2036, 2, 1, 10, tzinfo=UTC)
        stands = http.get("/api/stands").json()
        chosen = ["105"] + random.Random(75).sample([s["id"] for s in stands if s["id"] != "105"], 62)
        for stand in chosen:
            assert send(busy, stand, "ATR72", "CS-FUL").status_code == 201
        rows.append(measure("refused, 63 of 84 stands taken", lambda i: send(busy, "105", "A320"), 409, 5))

        full = datetime(2036, 3, 1, 10, tzinfo=UTC)
        for stand in [s["id"] for s in stands if s["maxWingspanM"] >= AIRCRAFT["B77W"]]:
            assert send(full, stand, "B77W", "CS-BIG").status_code == 201
        rows.append(measure("refused, no stand left (B777)", lambda i: send(full, "204", "B77W"), 409, 0))
    _clear_http_data()
    return rows


def main() -> None:
    results = {
        "measured_at": datetime.now().isoformat(timespec="minutes"),
        "machine": {
            "python": platform.python_version(),
            "system": platform.platform(),
            "cpus": os.cpu_count(),
        },
        "module_times": module_times(),
        "fill_up": [fill_up("105", "A320"), fill_up("204", "B77W"), fill_up("142", "A320")],
        "ana_removals": ana_removals(),
        "no_stand_left": no_stand_left(),
        "random_scenarios": random_scenarios(),
        "policies": policies(),
    }
    if "--no-http" not in sys.argv:
        results["http_times"] = http_times()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    for key, value in results.items():
        print(f"\n== {key}")
        for row in value if isinstance(value, list) else [value]:
            print(" ", json.dumps(row, ensure_ascii=False))


if __name__ == "__main__":
    main()
