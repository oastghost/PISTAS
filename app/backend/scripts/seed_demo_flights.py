"""Books a realistic set of flights from the seeded airlines for today and tomorrow, for demonstrations.

Run from app/backend with the stack up:   .venv/Scripts/python scripts/seed_demo_flights.py
Goes through the real API as the seeded dispatchers, so every rule applies. Safe to run again on
the same day: each flight has a fixed request id, so a second run books nothing new.
"""

import sys
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import get_settings

URL = "https://localhost:8443"

# (day offset, arrival hh:mm UTC, hours on stand, account, flight, registration, origin, type, stand, handler)
FLIGHTS = [
    (0, "13:05", 1.5, "tap", "TP1351", "CS-TVA", "LFPG", "A20N", "104", "Menzies"),
    (0, "13:40", 1.0, "easyjet", "U27621", "G-EZWA", "EGGW", "A320", "202", "Portway"),
    (0, "14:15", 3.0, "tap", "TP206", "CS-TOX", "KEWR", "A339", "142", "Menzies"),
    (0, "15:00", 1.25, "tap", "TP1013", "CS-TJR", "LEMD", "A21N", "114", "Menzies"),
    (0, "15:30", 1.0, "easyjet", "EZY8241", "OE-IZN", "LSGG", "A20N", "203", "Portway"),
    (0, "16:45", 2.0, "tap", "TP1239", "CS-TPV", "EDDF", "E195", "105", None),
    (0, "17:20", 1.0, "easyjet", "U28751", "G-UZHA", "EGKK", "A21N", "205", "Portway"),
    (0, "18:10", 4.0, "tap", "TP88", "CS-TUC", "SBGR", "A339", "143", "Menzies"),
    (0, "19:30", 1.0, "tap", "TP1907", "CS-TTO", "LPPR", "A319", "106", None),
    (1, "07:10", 1.5, "tap", "TP1145", "CS-TVF", "LIRF", "A20N", "104", "Menzies"),
    (1, "08:00", 1.0, "easyjet", "EZY7631", "OE-ICS", "LFPO", "A320", "202", "Portway"),
    (1, "09:25", 3.5, "tap", "TP238", "CS-TOP", "KJFK", "A339", "142", "Menzies"),
    (1, "10:40", 1.0, "easyjet", "U27503", "G-EZRA", "EGSS", "A20N", "203", "Portway"),
    (1, "12:15", 2.0, "tap", "TP1365", "CS-TXA", "EHAM", "A21N", "114", None),
    (0, "13:25", 1.25, "lufthansa", "LH1172", "D-AINK", "EDDF", "A20N", "115", "Portway"),
    (0, "16:05", 1.25, "lufthansa", "LH1166", "D-AIUZ", "EDDM", "A320", "116", "Portway"),
    (0, "14:30", 1.25, "airfrance", "AF1024", "F-HEPI", "LFPG", "A20N", "117", "Menzies"),
    (0, "18:35", 1.0, "airfrance", "AF1124", "F-HBNE", "LFPG", "A21N", "122", "Menzies"),
    (0, "15:10", 1.0, "iberia", "IB3108", "EC-NFZ", "LEMD", "A20N", "123", "Menzies"),
    (1, "09:05", 1.0, "iberia", "IB3104", "EC-MXV", "LEMD", "A320", "117", "Menzies"),
    (0, "14:45", 3.0, "emirates", "EK191", "A6-EQK", "OMDB", "B77W", "144", "Menzies"),
    (1, "14:45", 3.0, "emirates", "EK191", "A6-EPL", "OMDB", "B77W", "144", "Menzies"),
    (0, "17:00", 2.5, "africana", "AFV2026", "C9-AFV", "FQMA", "A339", "145", "Portway"),
    (1, "11:30", 1.5, "africana", "AV117", "C9-AFA", "FQMA", "A21N", "124", "Portway"),
]


def login(http: httpx.Client, username: str) -> dict:
    for _ in range(10):
        r = http.post(
            "/api/auth/login", json={"username": username, "password": get_settings().seed_password}
        )
        if r.status_code != 429:  # each load balancer allows 5 logins a minute per address
            break
        time.sleep(7)
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['token']}"}


def main() -> None:
    today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    now = datetime.now(UTC)
    booked = 0
    # verify=False: the stack uses a self-signed development certificate on localhost.
    with httpx.Client(base_url=URL, verify=False, timeout=30) as http:
        headers = {who: login(http, who) for who in {f[3] for f in FLIGHTS}}
        for day, hhmm, hours, who, flight, reg, origin, ac, stand, handler in FLIGHTS:
            hh, mm = map(int, hhmm.split(":"))
            start = today + timedelta(days=day, hours=hh, minutes=mm)
            if start <= now:
                print(f"skip  {flight:8} {start:%d/%m %H:%M} (already past)")
                continue
            body = {
                "requestId": str(uuid.uuid5(uuid.NAMESPACE_URL, f"pistas-demo/{start:%Y-%m-%d}/{flight}")),
                "standId": stand,
                "registration": reg,
                "flightNumber": flight,
                "origin": origin,
                "aircraftType": ac,
                "start": start.isoformat(),
                "end": (start + timedelta(hours=hours)).isoformat(),
                "handler": handler,
            }
            r = http.post("/api/reservations", json=body, headers=headers[who])
            if r.status_code != 201 and r.json().get("alternatives"):
                # The stand was taken: accept the first alternative the AI proposes.
                body = {**body, "standId": r.json()["alternatives"][0]["id"], "requestId": str(uuid.uuid4())}
                r = http.post("/api/reservations", json=body, headers=headers[who])
            if r.status_code in (200, 201):
                booked += 1
                print(f"ok    {flight:8} {start:%d/%m %H:%M} stand {r.json()['standId']}")
            else:
                print(f"FAIL  {flight:8} {start:%d/%m %H:%M} HTTP {r.status_code} {r.text[:160]}")
    print(f"{booked} of {len(FLIGHTS)} flights on the plan.")


if __name__ == "__main__":
    main()
