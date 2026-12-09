"""Random airport situations on the 84 real stands, in the shape the AI module receives.

Used by the tests and by scripts/measure_ai.py, so both talk about the same scenarios.
"""

import json
import random
from datetime import datetime, timedelta

from app.config import ROOT

SEED = ROOT / "db" / "seed"
STANDS = {s["id"]: s for s in json.loads((SEED / "stands.json").read_text(encoding="utf-8"))}
AIRCRAFT = {
    a["code"]: float(a["wingspan_m"])
    for a in json.loads((SEED / "aircraft_types.json").read_text(encoding="utf-8"))
}
DAY = datetime(2030, 6, 15)


def _interval(rng: random.Random) -> tuple[str, str]:
    start = DAY + timedelta(minutes=rng.randrange(0, 24 * 60, 15))
    end = start + timedelta(minutes=rng.choice([60, 90, 120, 180]))
    return start.isoformat(), end.isoformat()


def random_snapshot(rng: random.Random, reservations: int, removals: int = 3) -> dict:
    booked = []
    for _ in range(reservations):
        start, end = _interval(rng)
        booked.append({"stand": rng.choice(list(STANDS)), "start": start, "end": end})
    return {
        "turnaround_minutes": 30,
        "aircraft": dict(AIRCRAFT),
        "stands": {
            i: {"apron": s["apron"], "max_wingspan_m": float(s["max_wingspan_m"])} for i, s in STANDS.items()
        },
        "reservations": booked,
        "ana_removals": [
            {"registration": "CS-TNP", "stand": i} for i in rng.sample(list(STANDS), removals)
        ],
    }


def random_request(rng: random.Random, db: dict) -> dict:
    start, end = _interval(rng)
    return {
        "registration": "CS-TNP",
        "aircraft": rng.choice(list(AIRCRAFT)),
        "stand": rng.choice(list(db["stands"])),
        "start": start,
        "end": end,
    }
