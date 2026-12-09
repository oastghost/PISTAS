"""The simplest possible proposal (filter, then sort), kept as the oracle the AI module is tested
against. Deliberately obvious and written without the module, so a disagreement points at the CSP model.
"""

from datetime import datetime, timedelta


def first_fit(request: dict, db: dict, limit: int = 5) -> list[str]:
    gap = timedelta(minutes=db["turnaround_minutes"])
    start = datetime.fromisoformat(request["start"])
    until = datetime.fromisoformat(request["end"]) + gap
    busy = {
        r["stand"]
        for r in db["reservations"]
        if datetime.fromisoformat(r["start"]) < until and start < datetime.fromisoformat(r["end"]) + gap
    }
    banned = {r["stand"] for r in db["ana_removals"] if r["registration"] == request["registration"]}
    wingspan = db["aircraft"][request["aircraft"]]
    wanted_apron = db["stands"].get(request["stand"], {}).get("apron")
    candidates = [
        i
        for i, s in db["stands"].items()
        if i != request["stand"] and s["max_wingspan_m"] >= wingspan and i not in busy and i not in banned
    ]
    candidates.sort(
        key=lambda i: (db["stands"][i]["apron"] != wanted_apron, db["stands"][i]["max_wingspan_m"], i)
    )
    return candidates[:limit]
