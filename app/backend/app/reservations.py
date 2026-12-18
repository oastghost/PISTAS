"""Reservation rules. Every write is one transaction and the database decides conflicts.

The checks done in Python before writing are an optimisation and give nicer messages. The
guarantee is `stand_block UNIQUE (stand_id, occupied WITHOUT OVERLAPS)`.
"""

import random
import re
import time
import uuid
from datetime import UTC, datetime, timedelta

import pymysql

from . import stand_request
from .config import get_settings
from .db import DUPLICATE_KEY, RETRYABLE, error_code, transaction
from .errors import ApiError
from .schemas import StandOut, StandRequestIn
from .security import CurrentUser

FLIGHT_RE = re.compile(r"^[A-Z0-9]{2,10}$")
MAX_STAY = timedelta(hours=72)
MAX_ATTEMPTS = 6

_RESERVATION_COLUMNS = (
    "id, request_id, stand_id, registration, flight_number, origin, company, aircraft_type, "
    "starts_at AS start, ends_at AS end, status, handler"
)


def _naive_utc(value: datetime) -> datetime:
    return value.astimezone(UTC).replace(tzinfo=None)


def _minutes(value: datetime) -> int:
    """Minutes since the epoch for a naive UTC datetime."""
    return int(value.replace(tzinfo=UTC).timestamp() // 60)


def _aware(row: dict) -> dict:
    return {
        **row,
        "start": row["start"].replace(tzinfo=UTC),
        "end": row["end"].replace(tzinfo=UTC),
    }


def with_retry(operation):
    """Runs `operation` (one whole transaction), repeating it when Galera or InnoDB asks.

    Error 1213 is also how a lost cross-node race looks. Repeating the same request either
    wins or gets a true overlap error, so the dispatcher never sees a false refusal.
    """
    for attempt in range(MAX_ATTEMPTS):
        try:
            return operation()
        except pymysql.MySQLError as exc:
            if error_code(exc) not in RETRYABLE:
                raise
            time.sleep(random.uniform(0.01, 0.05) * (attempt + 1))
    raise ApiError("UNAVAILABLE", "O sistema está ocupado. Tente novamente dentro de instantes.")


def list_reservations(user: CurrentUser) -> list[dict]:
    sql = (
        f"SELECT {_RESERVATION_COLUMNS}, "
        "(SELECT name FROM app_user WHERE id = reservation.created_by) AS requested_by "
        "FROM reservation"
    )
    args: tuple = ()
    if user.role == "handler":
        # A handling company only sees requests addressed to it.
        sql += " WHERE handler = %s"
        args = (user.company,)
    with transaction() as cur:
        cur.execute(sql + " ORDER BY starts_at, id", args)
        return [_aware(r) for r in cur.fetchall()]


def flight_prefixes(cur, company: str | None) -> list[str]:
    cur.execute("SELECT prefix FROM airline_prefix WHERE airline = %s ORDER BY prefix", (company,))
    return [r["prefix"] for r in cur.fetchall()]


def _check_prefix(cur, user: CurrentUser, flight: str) -> None:
    """The flight number must be one of the airline's prefixes plus 1 to 4 digits (RYR1234, FR12A)."""
    prefixes = flight_prefixes(cur, user.company)
    if not prefixes:
        raise ApiError(
            "INVALID_INPUT",
            "A sua companhia ainda não tem prefixo de voo. Peça à supervisão da ANA para o definir.",
        )
    pattern = r"^(?:" + "|".join(re.escape(p) for p in prefixes) + r")\d{1,4}[A-Z]?$"
    if not re.match(pattern, flight):
        raise ApiError(
            "INVALID_INPUT",
            f"O número de voo de {user.company} tem de começar por {' ou '.join(prefixes)} "
            f"seguido de 1 a 4 algarismos (por exemplo {prefixes[0]}1234).",
        )


def _validate(cur, user: CurrentUser, req: StandRequestIn) -> tuple[dict, dict, str]:
    """Returns the aircraft type, the stand and the normalised arrival flight number."""
    flight = req.flight_number.upper()
    if not FLIGHT_RE.match(flight):
        raise ApiError("INVALID_INPUT", "Número de voo inválido.")
    _check_prefix(cur, user, flight)
    if req.end <= req.start or req.end - req.start > MAX_STAY:
        raise ApiError("INVALID_INPUT", "Período inválido.")

    cur.execute("SELECT code, wingspan_m, light FROM aircraft_type WHERE code = %s", (req.aircraft_type,))
    aircraft = cur.fetchone()
    if aircraft is None:
        raise ApiError("INVALID_INPUT", "Tipo de aeronave desconhecido.")

    cur.execute("SELECT id, name, critical, max_wingspan_m FROM stand WHERE id = %s", (req.stand_id,))
    stand = cur.fetchone()
    if stand is None:
        raise ApiError("INVALID_INPUT", "Stand desconhecido.")

    if req.handler:
        cur.execute("SELECT light_aircraft_only FROM handling_company WHERE name = %s", (req.handler,))
        company = cur.fetchone()
        if company is None:
            raise ApiError("INVALID_INPUT", "Empresa de assistência em terra desconhecida.")
        # The ANAC licence of some companies covers only aircraft up to 10 t or 20 seats.
        if company["light_aircraft_only"] and not aircraft["light"]:
            raise ApiError(
                "INVALID_INPUT",
                f"A {req.handler} só está licenciada para aeronaves até 10 t ou 20 lugares.",
            )
    return aircraft, stand, flight


def _snapshot(cur, user: CurrentUser, req: StandRequestIn, wingspan_m) -> tuple[dict, dict, list[dict]]:
    """Reads what the AI module needs and returns (request, db, stand rows).

    `db` has the same parts as the database.json of the Milestone 2 prototype: here they come from
    the tables stand, stand_block and removed_assignment.
    """
    gap = timedelta(minutes=get_settings().turnaround_minutes)
    starts, ends = _naive_utc(req.start), _naive_utc(req.end)

    cur.execute("SELECT id, name, apron, critical, category, max_wingspan_m FROM stand ORDER BY id")
    stands = cur.fetchall()
    # Only the blocks that can clash with this stay.
    cur.execute(
        "SELECT stand_id, occupied_from, occupied_to FROM stand_block "
        "WHERE occupied_from < %s AND occupied_to > %s",
        (ends + gap, starts),
    )
    blocks = cur.fetchall()
    cur.execute(
        "SELECT stand_id FROM removed_assignment WHERE company = %s AND registration = %s",
        (user.company, req.registration),
    )
    removed = cur.fetchall()

    request = {
        "registration": req.registration,
        "aircraft": req.aircraft_type,
        "stand": req.stand_id,
        "start": starts.isoformat(),
        "end": ends.isoformat(),
    }
    db = {
        "turnaround_minutes": get_settings().turnaround_minutes,
        "aircraft": {req.aircraft_type: float(wingspan_m)},
        "stands": {
            s["id"]: {"apron": s["apron"], "max_wingspan_m": float(s["max_wingspan_m"])} for s in stands
        },
        # occupied_to already includes the turnaround; the module adds it itself.
        "reservations": [
            {
                "stand": b["stand_id"],
                "start": b["occupied_from"].isoformat(),
                "end": (b["occupied_to"] - gap).isoformat(),
            }
            for b in blocks
        ],
        "ana_removals": [{"registration": req.registration, "stand": r["stand_id"]} for r in removed],
    }
    return request, db, stands


def _refusal(violated: list[str], request: dict, db: dict, stands: list[dict]) -> ApiError:
    """The error for a refused request: why, plus the stands the AI proposes instead."""
    by_id = {s["id"]: s for s in stands}
    stand = by_id[request["stand"]]
    reasons = {
        "TOO_SMALL": f"O {stand['name']} não aceita esta aeronave (limite {stand['critical']}).",
        "OCCUPIED": f"O {stand['name']} não está disponível neste período.",
        "REMOVED_BY_ANA": (
            f"O {stand['name']} foi retirado a esta aeronave pela ANA e não pode voltar a ser pedido."
        ),
    }
    proposed = stand_request.alternatives(request, db)
    return ApiError(
        "STAND_TOO_SMALL" if "TOO_SMALL" in violated else "STAND_UNAVAILABLE",
        " ".join(reasons[rule] for rule in violated),
        violated=violated,
        alternatives=[StandOut.model_validate(by_id[i]).model_dump(by_alias=True) for i in proposed],
    )


def _create(user: CurrentUser, req: StandRequestIn) -> dict:
    gap = timedelta(minutes=get_settings().turnaround_minutes)
    starts, ends = _naive_utc(req.start), _naive_utc(req.end)

    with transaction() as cur:
        # Idempotency: the same request id returns the first result and creates nothing.
        cur.execute(
            f"SELECT {_RESERVATION_COLUMNS} FROM reservation WHERE request_id = %s", (req.request_id,)
        )
        existing = cur.fetchone()
        if existing:
            if existing["company"] != user.company:
                raise ApiError("INVALID_INPUT", "Identificador de pedido já utilizado.")
            return _aware(existing)

        aircraft, stand, flight = _validate(cur, user, req)

        # The AI module decides whether the requested stand is correct for this stay.
        request, db, stands = _snapshot(cur, user, req, aircraft["wingspan_m"])
        approved, violated = stand_request.verify(request, db)
        if not approved:
            raise _refusal(violated, request, db, stands)

        reservation_id = str(uuid.uuid4())
        occupied_to = ends + gap
        cur.execute(
            "INSERT INTO reservation (id, request_id, stand_id, registration, flight_number, origin, "
            "company, aircraft_type, starts_at, ends_at, handler, created_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                reservation_id,
                req.request_id,
                stand["id"],
                req.registration,
                flight,
                req.origin,
                user.company,
                req.aircraft_type,
                starts,
                ends,
                req.handler or None,
                user.id,
            ),
        )
        try:
            cur.execute(
                "INSERT INTO stand_block (reservation_id, stand_id, occupied_from, occupied_to) "
                "VALUES (%s, %s, %s, %s)",
                (reservation_id, stand["id"], starts, occupied_to),
            )
        except pymysql.IntegrityError as exc:
            if error_code(exc) == DUPLICATE_KEY:
                # Somebody committed an overlapping block between our check and our write.
                raise _refusal(["OCCUPIED"], request, db, stands) from None
            raise

        cur.execute(f"SELECT {_RESERVATION_COLUMNS} FROM reservation WHERE id = %s", (reservation_id,))
        return _aware(cur.fetchone())


def request_stand(user: CurrentUser, req: StandRequestIn) -> dict:
    try:
        return with_retry(lambda: _create(user, req))
    except pymysql.IntegrityError as exc:
        # Two requests with the same id raced: the loser reads the winner's reservation.
        if error_code(exc) == DUPLICATE_KEY and "uq_reservation_request" in str(exc):
            return with_retry(lambda: _create(user, req))
        raise


def _remove(user: CurrentUser, reservation_id: str) -> None:
    with transaction() as cur:
        _remove_in(cur, user, reservation_id)


def _remove_in(cur, user: CurrentUser, reservation_id: str) -> None:
    """Removes an approved allocation inside the caller's transaction."""
    cur.execute(
        "SELECT id, stand_id, registration, flight_number, company, status FROM reservation "
        "WHERE id = %s FOR UPDATE",
        (reservation_id,),
    )
    row = cur.fetchone()
    if row is None or row["status"] != "approved":
        raise ApiError("NOT_FOUND", "Reserva não encontrada.")
    cur.execute("SELECT name FROM stand WHERE id = %s", (row["stand_id"],))
    stand_name = cur.fetchone()["name"]

    # Removal, notice and audit entry are one transaction: all or nothing.
    cur.execute("UPDATE reservation SET status = 'removed' WHERE id = %s", (row["id"],))
    cur.execute("DELETE FROM stand_block WHERE reservation_id = %s", (row["id"],))
    cur.execute(
        "INSERT INTO removed_assignment (company, flight_number, registration, stand_id) "
        "VALUES (%s, %s, %s, %s)",
        (row["company"], row["flight_number"], row["registration"], row["stand_id"]),
    )
    cur.execute(
        "INSERT INTO notice (id, reservation_id, company, message) VALUES (%s, %s, %s, %s)",
        (
            str(uuid.uuid4()),
            row["id"],
            row["company"],
            f"A ANA removeu a alocação da aeronave {row['registration']} no {stand_name}. "
            f"Para esclarecimentos contacte a ANA: {get_settings().ana_phone}.",
        ),
    )
    cur.execute(
        "INSERT INTO audit_log (user_id, username, action, detail) VALUES (%s, %s, 'ana_removal', %s)",
        (user.id, user.username, f"reservation {row['id']} registration {row['registration']}"),
    )


def remove(user: CurrentUser, reservation_id: str) -> None:
    with_retry(lambda: _remove(user, reservation_id))


def list_notices(user: CurrentUser) -> list[dict]:
    """The airline's notices this person has not dismissed yet."""
    with transaction() as cur:
        cur.execute(
            "SELECT id, reservation_id, company, message, created_at FROM notice n "
            "WHERE company = %s AND NOT EXISTS "
            "(SELECT 1 FROM notice_read r WHERE r.notice_id = n.id AND r.user_id = %s) "
            "ORDER BY created_at, id",
            (user.company, user.id),
        )
        return [{**r, "created_at": r["created_at"].replace(tzinfo=UTC)} for r in cur.fetchall()]


def dismiss_notice(user: CurrentUser, notice_id: str) -> None:
    with transaction() as cur:
        cur.execute("SELECT 1 FROM notice WHERE id = %s AND company = %s", (notice_id, user.company))
        if cur.fetchone() is None:
            raise ApiError("NOT_FOUND", "Aviso não encontrado.")
        cur.execute(
            "INSERT IGNORE INTO notice_read (notice_id, user_id) VALUES (%s, %s)", (notice_id, user.id)
        )


def dismiss_all_notices(user: CurrentUser) -> None:
    with transaction() as cur:
        cur.execute(
            "INSERT IGNORE INTO notice_read (notice_id, user_id) "
            "SELECT id, %s FROM notice WHERE company = %s",
            (user.id, user.company),
        )


_REPORT_SELECT = (
    "SELECT r.id, r.reservation_id, r.text, u.name AS author, r.created_at, "
    "v.registration, v.flight_number, v.aircraft_type, v.stand_id, "
    "r.decision, d.name AS decided_by, r.decided_at "
    "FROM report r JOIN app_user u ON u.id = r.author_id "
    "JOIN reservation v ON v.id = r.reservation_id "
    "LEFT JOIN app_user d ON d.id = r.decided_by "
)


def _report_out(row: dict) -> dict:
    decided_at = row["decided_at"]
    return {
        **row,
        "created_at": row["created_at"].replace(tzinfo=UTC),
        "decided_at": decided_at.replace(tzinfo=UTC) if decided_at else None,
    }


def create_report(user: CurrentUser, reservation_id: str, text: str) -> dict:
    report_id = str(uuid.uuid4())
    with transaction() as cur:
        cur.execute("SELECT 1 FROM reservation WHERE id = %s", (reservation_id,))
        if cur.fetchone() is None:
            raise ApiError("NOT_FOUND", "Reserva não encontrada.")
        cur.execute(
            "INSERT INTO report (id, reservation_id, author_id, text) VALUES (%s, %s, %s, %s)",
            (report_id, reservation_id, user.id, text),
        )
        cur.execute(_REPORT_SELECT + "WHERE r.id = %s", (report_id,))
        return _report_out(cur.fetchone())


def list_reports() -> list[dict]:
    with transaction() as cur:
        cur.execute(_REPORT_SELECT + "ORDER BY r.created_at, r.id")
        return [_report_out(r) for r in cur.fetchall()]


def _decide_report(user: CurrentUser, report_id: str, decision: str) -> dict:
    with transaction() as cur:
        # Locks the report, so two ANA operators deciding at once cannot both act on it.
        cur.execute("SELECT id, reservation_id, decision FROM report WHERE id = %s FOR UPDATE", (report_id,))
        report = cur.fetchone()
        if report is None:
            raise ApiError("NOT_FOUND", "Reporte não encontrado.")
        if report["decision"] is not None:
            raise ApiError("CONFLICT", "Este reporte já foi tratado.")
        if decision == "removed":
            cur.execute("SELECT status FROM reservation WHERE id = %s", (report["reservation_id"],))
            # Already removed from the plan (by another report or by hand): nothing left to remove.
            if cur.fetchone()["status"] == "approved":
                _remove_in(cur, user, report["reservation_id"])
        # Decision, removal and audit entry commit together or not at all.
        cur.execute(
            "UPDATE report SET decision = %s, decided_by = %s, decided_at = UTC_TIMESTAMP() WHERE id = %s",
            (decision, user.id, report_id),
        )
        cur.execute(
            "INSERT INTO audit_log (user_id, username, action, detail) VALUES (%s, %s, %s, %s)",
            (user.id, user.username, f"report_{decision}", f"report {report_id}"),
        )
        cur.execute(_REPORT_SELECT + "WHERE r.id = %s", (report_id,))
        return _report_out(cur.fetchone())


def decide_report(user: CurrentUser, report_id: str, decision: str) -> dict:
    return with_retry(lambda: _decide_report(user, report_id, decision))
