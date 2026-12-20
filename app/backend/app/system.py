"""The supervisor's view of the running system: which nodes this request went through, and
whether each node of each tier answers.

The frontend and the load balancer put their names in X-Frontend and X-Gateway (see the two
nginx.conf). The backend adds its own name and the Galera node its connection landed on. The
other nodes are probed here, in parallel, with short timeouts: backends and load balancers over
HTTP on the app network, frontends through a load balancer (the backends cannot reach the web
network), Galera nodes by asking each for its replication state.
"""

import json
import socket
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Annotated, Literal

import pymysql
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from .config import get_settings
from .db import transaction
from .schemas import CamelModel
from .security import CurrentUser, require_role

router = APIRouter(prefix="/api/admin")
Supervisor = Annotated[CurrentUser, Depends(require_role("ana_supervisor"))]

TIMEOUT = 1.5
# A backend's /health can take a few seconds when database nodes are down (it tries them first).
BACKEND_TIMEOUT = 5.0
Status = Literal["up", "readonly", "down", "unknown"]  # readonly: answers, no quorum


class NodeOut(BaseModel):
    name: str
    status: Status
    detail: str | None = None


class TierOut(CamelModel):
    key: str
    label: str
    nodes: list[NodeOut]
    path: str | None = None  # the node of this tier that served this request, if known


class SystemOut(CamelModel):
    checked_at: datetime
    read_only: bool  # this answer came from a database node without quorum
    tiers: list[TierOut]


def _names(value: str) -> list[str]:
    return [n.strip() for n in value.split(",") if n.strip()]


def _http_ok(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT) as r:  # noqa: S310 (internal names only)
            return r.status == 200
    except OSError:
        return False


def _probe_http(name: str, url: str) -> NodeOut:
    return NodeOut(name=name, status="up" if _http_ok(url) else "down")


def _probe_backend(name: str) -> NodeOut:
    try:
        with urllib.request.urlopen(f"http://{name}:8000/health", timeout=BACKEND_TIMEOUT) as r:  # noqa: S310
            status = json.load(r).get("status") if r.status == 200 else None
    except (OSError, ValueError):
        status = None
    if status == "read_only":
        return NodeOut(name=name, status="readonly", detail="só leitura")
    return NodeOut(name=name, status="up" if status == "ok" else "down")


def _probe_web(name: str, gateways: list[str]) -> NodeOut:
    # The entrance and the frontends are on the web network, which the backends cannot reach.
    # A node counts as down only if a load balancer answered and the node did not.
    for gateway in gateways:
        if _http_ok(f"http://{gateway}/gateway-health"):
            ok = _http_ok(f"http://{gateway}/probe/{name}")
            return NodeOut(name=name, status="up" if ok else "down")
    return NodeOut(name=name, status="unknown", detail="sem balanceador para perguntar")


def _probe_galera(host: str) -> NodeOut:
    s = get_settings()
    try:
        conn = pymysql.connect(
            host=host,
            port=s.db_port,
            user=s.db_user,
            password=s.db_password,
            connect_timeout=2,
            read_timeout=2,
        )
    except pymysql.MySQLError:
        return NodeOut(name=host, status="down")
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT @@wsrep_on")
            if not cur.fetchone()[0]:  # a single database without Galera (development)
                return NodeOut(name=host, status="up", detail="nó único, sem Galera")
            cur.execute(
                "SHOW STATUS WHERE Variable_name IN "
                "('wsrep_local_state_comment', 'wsrep_cluster_status', 'wsrep_cluster_size')"
            )
            values = dict(cur.fetchall())
    except pymysql.MySQLError:
        return NodeOut(name=host, status="down")
    finally:
        conn.close()
    state = values.get("wsrep_local_state_comment", "?")
    primary = values.get("wsrep_cluster_status") == "Primary"
    detail = f"{state}, cluster de {values.get('wsrep_cluster_size', '?')}"
    if not primary:
        # Still answers reads (wsrep_dirty_reads), refuses every write.
        return NodeOut(name=host, status="readonly", detail=f"sem quórum, só leitura ({state})")
    return NodeOut(name=host, status="up" if state == "Synced" else "down", detail=detail)


@router.get("/system", response_model=SystemOut)
def system(request: Request, _: Supervisor) -> dict:
    s = get_settings()
    entrances, frontends, gateways, backends = (
        _names(s.topology_entrances),
        _names(s.topology_frontends),
        _names(s.topology_gateways),
        _names(s.topology_backends),
    )
    databases = sorted(_names(s.db_hosts or s.db_host))  # same order whatever node is preferred
    me = socket.gethostname()

    with transaction() as cur:
        db_node = cur.connection.host
        read_only = cur.connection.read_only

    with ThreadPoolExecutor(max_workers=12) as pool:
        e = [pool.submit(_probe_web, n, gateways) for n in entrances]
        f = [pool.submit(_probe_web, n, gateways) for n in frontends]
        g = [pool.submit(_probe_http, n, f"http://{n}/gateway-health") for n in gateways]
        b = [
            pool.submit(
                lambda n=n: (
                    NodeOut(name=n, status="readonly", detail="só leitura")
                    if read_only
                    else NodeOut(name=n, status="up")
                )
            )
            if n == me
            else pool.submit(_probe_backend, n)
            for n in backends
        ]
        d = [pool.submit(_probe_galera, h) for h in databases]
        results = {k: [x.result() for x in v] for k, v in {"e": e, "f": f, "g": g, "b": b, "d": d}.items()}

    return {
        "checked_at": datetime.now(UTC),
        "read_only": read_only,
        "tiers": [
            {
                "key": "entrance",
                "label": "Entrada (HTTPS)",
                "nodes": results["e"],
                "path": request.headers.get("x-entrance"),
            },
            {
                "key": "frontend",
                "label": "Frontends",
                "nodes": results["f"],
                "path": request.headers.get("x-frontend"),
            },
            {
                "key": "gateway",
                "label": "Balanceadores (nginx)",
                "nodes": results["g"],
                "path": request.headers.get("x-gateway"),
            },
            {"key": "backend", "label": "Backends (FastAPI)", "nodes": results["b"], "path": me},
            {
                "key": "database",
                "label": "Base de dados (Galera)",
                "nodes": results["d"],
                "path": db_node,
            },
        ],
    }
