"""Proves the AI flow against the running stack: book, ask again, get alternatives, accept one.

Run from app/backend with the stack up:   .venv/Scripts/python scripts/prove_flow.py
Uses a random day far in the future, so it never collides with real use or with itself.
"""

import json
import random
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import get_settings  # noqa: E402

URL = "https://localhost:8443"
START = datetime(2032, 1, 1, 10, tzinfo=UTC) + timedelta(days=random.randrange(3000))


def body(stand: str, registration: str, flight: str) -> dict:
    return {
        "requestId": str(uuid.uuid4()),
        "standId": stand,
        "registration": registration,
        "flightNumber": flight,
        "origin": "LEMD",
        "aircraftType": "A320",
        "start": START.isoformat(),
        "end": (START + timedelta(hours=1)).isoformat(),
        "handler": None,
    }


def show(step: str, response: httpx.Response) -> dict:
    data = response.json()
    if response.status_code == 201:
        summary = {"standId": data["standId"], "registration": data["registration"], "status": data["status"]}
    else:
        summary = {**data, "alternatives": [s["id"] for s in data.get("alternatives", [])]}
    print(f"{step}\n  HTTP {response.status_code} {json.dumps(summary, ensure_ascii=False)}")
    return data


def main() -> None:
    # verify=False: the stack uses a self-signed development certificate on localhost.
    with httpx.Client(base_url=URL, verify=False, timeout=30) as http:
        login = http.post(
            "/api/auth/login", json={"username": "tap", "password": get_settings().seed_password}
        )
        login.raise_for_status()
        http.headers["Authorization"] = f"Bearer {login.json()['token']}"
        print(f"Day used: {START:%Y-%m-%d}, 10:00 to 11:00 UTC")

        first = http.post("/api/reservations", json=body("105", "CS-DMA", "TP101"))
        show("1. Book stand 105", first)
        assert first.status_code == 201

        refused = http.post("/api/reservations", json=body("105", "CS-DMB", "TP102"))
        data = show("2. Another aircraft asks for the same stand and time", refused)
        assert refused.status_code == 409 and data["alternatives"]

        taken = data["alternatives"][0]["id"]
        accepted = http.post("/api/reservations", json=body(taken, "CS-DMB", "TP102"))
        show(f"3. Accept the first alternative ({taken})", accepted)
        assert accepted.status_code == 201
        print("Flow OK")


if __name__ == "__main__":
    main()
