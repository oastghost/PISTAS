"""Turns an aircraft type CSV into app/db/seed/aircraft_types_extra.json.

Usage: python scripts/import_aircraft.py path/to/aircraft_types.csv

Source: github.com/laegsgaardTroels/whatisflying-db, data/aircraft_types.csv (ODbL 1.0).
Types already in aircraft_types.json keep the values there. Types without a wingspan are skipped.
aircraft_corrections.json then fills gaps and fixes wrong values, with the source of each.
"""

import csv
import json
import re
import sys
from pathlib import Path

SEED = Path(__file__).resolve().parents[2] / "db" / "seed"
# ICAO aerodrome reference code letter, by wingspan in metres.
CATEGORIES = ((15, "A"), (24, "B"), (36, "C"), (52, "D"), (65, "E"))


def category(wingspan: float) -> str:
    return next((letter for limit, letter in CATEGORIES if wingspan < limit), "F")


def convert(rows, known: set[str], corrections=()) -> list[dict]:
    types: dict[str, dict] = {}
    for row in rows:
        code = (row["icao_code"] or "").strip().upper()
        try:
            wingspan = round(float(row["wingspan"]), 2)
        except (TypeError, ValueError):
            continue
        if code in known or not re.fullmatch(r"[A-Z0-9]{2,4}", code) or not 0 < wingspan < 100:
            continue
        # Several rows may share a code: keep the widest, so a stand is never too small.
        if code not in types or wingspan > types[code]["wingspan_m"]:
            maker, name = (row.get("manufacturer") or "").strip(), (row.get("name") or "").strip()
            label = name if name.lower().startswith(maker.lower()) else f"{maker} {name}"
            types[code] = {
                "code": code,
                "label": label.strip()[:40] or code,
                "category": category(wingspan),
                "wingspan_m": wingspan,
            }
    for fix in corrections:
        code, wingspan = fix["code"], fix["wingspan_m"]
        if code not in known:
            label = types.get(code, fix)["label"]
            types[code] = {
                "code": code,
                "label": label,
                "category": category(wingspan),
                "wingspan_m": wingspan,
            }
    return [types[code] for code in sorted(types)]


def main(source: str) -> None:
    base = json.loads((SEED / "aircraft_types.json").read_text(encoding="utf-8"))
    curated = {a["code"]: a for a in base}
    with open(source, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    # Sanity check on units and quality before trusting the file.
    for row in rows:
        code = row["icao_code"]
        if code in curated and row["wingspan"]:
            print(f"{code}: file {row['wingspan']} m, app {curated[code]['wingspan_m']} m")
    corrections = json.loads((SEED / "aircraft_corrections.json").read_text(encoding="utf-8"))
    types = convert(rows, set(curated), corrections)
    (SEED / "aircraft_types_extra.json").write_text(
        json.dumps(types, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"{len(rows)} rows read, {len(types)} types added to the {len(curated)} already there")


if __name__ == "__main__":
    main(sys.argv[1])
