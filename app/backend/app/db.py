import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

import pymysql
from pymysql.cursors import DictCursor

from .config import get_settings

# MySQL/MariaDB error numbers the code reacts to.
DUPLICATE_KEY = 1062
DEADLOCK = 1213  # Galera certification failure shows up as a deadlock
LOCK_WAIT_TIMEOUT = 1205
NOT_PRIMARY = 1047  # a Galera node without quorum refuses everything
CANNOT_CONNECT = 2003
SERVER_GONE = 2006
LOST_CONNECTION = 2013
# Repeating the whole transaction is safe for these: nothing was committed, or the request id
# makes the repeat idempotent.
RETRYABLE = (DEADLOCK, LOCK_WAIT_TIMEOUT, NOT_PRIMARY, CANNOT_CONNECT, SERVER_GONE, LOST_CONNECTION)

BAD_NODE_SECONDS = 5.0  # 15 s for a node that did not answer at all, see _mark_bad
# host -> (until when it is skipped, rank): rank 1 answered without quorum, rank 2 did not answer.
_bad_until: dict[str, tuple[float, int]] = {}
NO_QUORUM, UNREACHABLE = 1, 2

# Set per request by the middleware in main.py. A dict, not a bool, so that the endpoint's worker
# thread (which runs in a copy of the context) can report back that it used a read-only node.
request_state: ContextVar[dict | None] = ContextVar("request_state", default=None)


class ReadOnlyError(Exception):
    """A write was attempted while the only node left has no quorum. Nothing was written."""


def _hosts() -> list[str]:
    s = get_settings()
    configured = [h.strip() for h in (s.db_hosts or s.db_host).split(",") if h.strip()]
    now = time.monotonic()
    healthy = [h for h in configured if _bad_until.get(h, (0.0, 0))[0] <= now]
    recently_bad = sorted((h for h in configured if h not in healthy), key=lambda h: _bad_until[h][1])
    return healthy + recently_bad


def _recently_bad(host: str) -> bool:
    return _bad_until.get(host, (0.0, 0))[0] > time.monotonic()


def _mark_bad(host: str, rank: int = UNREACHABLE) -> None:
    # A dead node costs a connect timeout on every try, so it is skipped for longer.
    seconds = BAD_NODE_SECONDS * (3 if rank == UNREACHABLE else 1)
    _bad_until[host] = (time.monotonic() + seconds, rank)


class NotReady(Exception):
    """The node answers but is not part of a working cluster (no quorum, or still joining)."""


def _probe(conn: pymysql.Connection) -> None:
    # A Galera node without quorum still answers SELECT 1; only wsrep_ready tells.
    # MariaDB has the wsrep status variables even without Galera, hence @@wsrep_on first.
    with conn.cursor(pymysql.cursors.Cursor) as cur:
        cur.execute("SELECT @@wsrep_on")
        if not cur.fetchone()[0]:
            return
        cur.execute("SHOW GLOBAL STATUS LIKE 'wsrep_ready'")
        row = cur.fetchone()
    if row is None or row[1] != "ON":
        raise NotReady


def connect(**overrides) -> pymysql.Connection:
    """Connects to the first node that answers a query. A node that lost quorum accepts the
    connection but refuses every statement, so the probe is what tells it apart."""
    s = get_settings()
    params = {
        "port": s.db_port,
        "user": s.db_user,
        "password": s.db_password,
        "database": s.db_name,
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "autocommit": False,
        "connect_timeout": 2,
        "read_timeout": 20,
        "write_timeout": 20,
    }
    params.update(overrides)
    last_error: Exception | None = None
    lone: pymysql.Connection | None = None  # a node that answers but has no quorum
    for host in _hosts():
        if lone is not None and _recently_bad(host):
            continue  # a read-only node is in hand; do not wait again on nodes that just failed
        try:
            conn = pymysql.connect(host=host, **params)
        except pymysql.MySQLError as exc:
            _mark_bad(host)
            last_error = exc
            continue
        try:
            _probe(conn)
            if s.wsrep_sync_wait:
                with conn.cursor() as cur:
                    cur.execute("SET SESSION wsrep_sync_wait = %s", (s.wsrep_sync_wait,))
        except NotReady:
            _mark_bad(host, NO_QUORUM)
            last_error = pymysql.OperationalError(NOT_PRIMARY, f"{host} has no quorum")
            if lone is None:
                lone = conn
            else:
                conn.close()
            continue
        except pymysql.MySQLError as exc:
            _mark_bad(host)
            last_error = exc
            conn.close()
            continue
        if lone is not None:
            lone.close()
        conn.read_only = False
        return conn
    if lone is not None:
        read_only = _read_only(lone)
        if read_only is not None:
            return read_only
    assert last_error is not None
    raise last_error


def _read_only(conn: pymysql.Connection) -> pymysql.Connection | None:
    """No node has quorum, but this one still answers: serve reads from it. Its data is what the
    cluster had when it lost the others; it refuses every write (error 1047), so it cannot drift
    apart from them. Writing alone would risk two halves of the cluster with different bookings."""
    try:
        with conn.cursor() as cur:
            cur.execute("SET SESSION wsrep_dirty_reads = ON")
            cur.execute("SELECT 1")
    except pymysql.MySQLError:
        conn.close()
        return None
    conn.read_only = True
    state = request_state.get()
    if state is not None:
        state["read_only"] = True
    return conn


@contextmanager
def transaction() -> Iterator[pymysql.cursors.DictCursor]:
    """One connection, one transaction. Commits on success, rolls back on any exception."""
    conn = connect()
    try:
        with conn.cursor() as cur:
            yield cur
        conn.commit()
    except BaseException as exc:
        try:
            conn.rollback()
        except pymysql.MySQLError:
            pass  # the connection is gone, the server rolled the transaction back
        if conn.read_only and isinstance(exc, pymysql.MySQLError) and error_code(exc) == NOT_PRIMARY:
            raise ReadOnlyError from exc
        if isinstance(exc, pymysql.MySQLError) and error_code(exc) in (
            NOT_PRIMARY,
            SERVER_GONE,
            LOST_CONNECTION,
        ):
            _mark_bad(conn.host, NO_QUORUM if error_code(exc) == NOT_PRIMARY else UNREACHABLE)
        raise
    finally:
        conn.close()


def error_code(exc: pymysql.MySQLError) -> int:
    return exc.args[0] if exc.args and isinstance(exc.args[0], int) else 0
