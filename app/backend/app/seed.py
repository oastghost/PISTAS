"""Loads reference data (stands, aircraft types) and the staff accounts.

Accounts are created here only: there is no registration in the app. All seeded accounts get
the password from SEED_PASSWORD (.env), hashed with Argon2id. Safe to run again.
"""

import json
import sys

from .config import ROOT, get_settings
from .db import connect
from .security import hash_password

SEED_DIR = ROOT / "db" / "seed"

# username, display name, role, company. The airlines' and handlers' staff are simulated.
ACCOUNTS = [
    ("tap", "Despachante TAP", "despachante", "TAP"),
    ("tap2", "Despachante TAP (turno 2)", "despachante", "TAP"),
    ("easyjet", "Despachante easyJet", "despachante", "easyJet"),
    ("easyjet2", "Despachante easyJet (turno 2)", "despachante", "easyJet"),
    ("lufthansa", "Despachante Lufthansa", "despachante", "Lufthansa"),
    ("airfrance", "Despachante Air France", "despachante", "Air France"),
    ("iberia", "Despachante Iberia", "despachante", "Iberia"),
    ("emirates", "Despachante Emirates", "despachante", "Emirates"),
    ("africana", "Despachante Africana Virtual Airways", "despachante", "Africana Virtual Airways"),
    ("supervisor", "Supervisão ANA", "ana_supervisor", None),
    ("ana", "Operações ANA", "ana", None),
    ("ana2", "Operações ANA (turno 2)", "ana", None),
    ("ana3", "Operações ANA (piquete)", "ana", None),
    ("atc", "Controlador de tráfego", "controlador", None),
    ("menzies", "Menzies", "handler", "Menzies"),
    ("portway", "Portway", "handler", "Portway"),
    ("omni", "Omni Handling", "handler", "Omni Handling"),
    ("safeport", "Safeport", "handler", "Safeport"),
    ("execujet", "Execujet", "handler", "Execujet"),
    ("gestavia", "Gestavia", "handler", "Gestavia"),
    ("blueaviation", "Blue Aviation", "handler", "Blue Aviation"),
]

# Companies licensed by ANAC for third-party ramp handling (category 5) at LPPT, from the ANAC list
# of 26/10/2026. Menzies is the trade name of SPdH. True = licensed only for aircraft up to 10 t
# MTOW or 20 seats (see db/seed/light_aircraft.json).
HANDLING_COMPANIES = [
    ("Menzies", False),
    ("Portway", False),
    ("Omni Handling", True),
    ("Safeport", True),
    ("Execujet", True),
    ("Gestavia", True),
    ("Blue Aviation", True),
]


# Flight number prefixes of the simulated airlines. Real ones are added by the supervisor.
AIRLINE_PREFIXES = {
    "TAP": ["TAP", "TP"],
    "easyJet": ["EZY", "U2"],
    "Lufthansa": ["DLH", "LH"],
    "Air France": ["AFR", "AF"],
    "Iberia": ["IBE", "IB"],
    "Emirates": ["UAE", "EK"],
    "Africana Virtual Airways": ["AFV", "AV"],
}


def seed(password: str, **connection_overrides) -> None:
    stands = json.loads((SEED_DIR / "stands.json").read_text(encoding="utf-8"))
    aircraft = json.loads((SEED_DIR / "aircraft_types.json").read_text(encoding="utf-8"))
    # Optional long list made by scripts/import_aircraft.py.
    extra = SEED_DIR / "aircraft_types_extra.json"
    if extra.exists():
        aircraft += json.loads(extra.read_text(encoding="utf-8"))
    conn = connect(autocommit=False, **connection_overrides)
    try:
        with conn.cursor() as cur:
            for s in stands:
                cur.execute(
                    "INSERT INTO stand (id, name, apron, critical, category, max_wingspan_m) "
                    "VALUES (%(id)s, %(name)s, %(apron)s, %(critical)s, %(category)s, %(max_wingspan_m)s) "
                    "ON DUPLICATE KEY UPDATE name=VALUES(name), apron=VALUES(apron), "
                    "critical=VALUES(critical), category=VALUES(category), "
                    "max_wingspan_m=VALUES(max_wingspan_m)",
                    s,
                )
            for a in aircraft:
                cur.execute(
                    "INSERT INTO aircraft_type (code, label, category, wingspan_m) "
                    "VALUES (%(code)s, %(label)s, %(category)s, %(wingspan_m)s) "
                    "ON DUPLICATE KEY UPDATE label=VALUES(label), category=VALUES(category), "
                    "wingspan_m=VALUES(wingspan_m)",
                    a,
                )
            light = json.loads((SEED_DIR / "light_aircraft.json").read_text(encoding="utf-8"))["codes"]
            cur.execute("UPDATE aircraft_type SET light = 0")
            cur.executemany("UPDATE aircraft_type SET light = 1 WHERE code = %s", [(c,) for c in light])
            for name, light_only in HANDLING_COMPANIES:
                cur.execute(
                    "INSERT INTO handling_company (name, light_aircraft_only) VALUES (%s, %s) "
                    "ON DUPLICATE KEY UPDATE light_aircraft_only = VALUES(light_aircraft_only)",
                    (name, int(light_only)),
                )
            for airline in sorted({a[3] for a in ACCOUNTS if a[2] == "despachante"}):
                cur.execute("INSERT IGNORE INTO airline (name) VALUES (%s)", (airline,))
            for airline, prefixes in AIRLINE_PREFIXES.items():
                for prefix in prefixes:
                    cur.execute(
                        "INSERT IGNORE INTO airline_prefix (prefix, airline) VALUES (%s, %s)",
                        (prefix, airline),
                    )
            for username, name, role, company in ACCOUNTS:
                cur.execute(
                    "INSERT INTO app_user (username, password_hash, name, role, company) "
                    "VALUES (%s, %s, %s, %s, %s) "
                    "ON DUPLICATE KEY UPDATE password_hash=VALUES(password_hash), name=VALUES(name), "
                    "role=VALUES(role), company=VALUES(company)",
                    (username, hash_password(password), name, role, company),
                )
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    pw = get_settings().seed_password
    if not pw:
        sys.exit("Set SEED_PASSWORD in .env (see .env.example)")
    seed(pw)
    print(f"seeded {len(ACCOUNTS)} accounts, stands and aircraft types")
