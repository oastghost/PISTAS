"""Airlines, dispatcher accounts and the ana_supervisor role."""

import itertools
import uuid
from datetime import timedelta

import httpx

from tests.conftest import Client

H = timedelta(hours=1)
PASSWORD = "a-long-temporary-password"


_prefix_counter = itertools.count()


def _new_airline(sup: Client, name: str, *prefixes: str) -> list[str]:
    """Creates an airline with prefixes of its own (a fresh one unless given) and returns them."""
    prefixes = prefixes or (f"Y{next(_prefix_counter):02d}",)
    r = sup.http.post("/api/admin/airlines", json={"name": name, "prefixes": list(prefixes)})
    assert r.status_code == 201, r.text
    return list(prefixes)


def _new_dispatcher(sup: Client, server: str, airline: str, username: str | None = None) -> dict:
    username = username or f"d{uuid.uuid4().hex[:8]}"
    r = sup.http.post(
        "/api/admin/users",
        json={
            "username": username,
            "name": f"Despachante {airline}",
            "role": "despachante",
            "company": airline,
            "password": PASSWORD,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


FINAL = "my-own-final-password-9"


def _raw_login(server: str, username: str, password: str) -> httpx.Response:
    return httpx.post(f"{server}/api/auth/login", json={"username": username, "password": password})


def _login(server: str, username: str, password: str = PASSWORD) -> httpx.Client:
    """Logs in and, for an account with a temporary password, completes the first-login change
    (to FINAL), so the returned client can use the whole API."""
    r = _raw_login(server, username, password)
    assert r.status_code == 200, r.text
    http = httpx.Client(base_url=server, timeout=30)
    http.headers["Authorization"] = f"Bearer {r.json()['token']}"
    if r.json()["user"]["mustChangePassword"]:
        done = http.post(
            "/api/auth/change-password", json={"currentPassword": password, "newPassword": FINAL}
        )
        assert done.status_code == 200, done.text
    return http


def test_only_the_supervisor_can_manage_accounts(login):
    for who in ("tap", "ana", "atc", "menzies"):
        c = login(who)
        assert c.http.get("/api/admin/users").status_code == 403, who
        assert (
            c.http.post("/api/admin/airlines", json={"name": "X Air", "prefixes": ["XA"]}).status_code == 403
        ), who
    assert login("supervisor").http.get("/api/admin/users").status_code == 200


def test_new_airline_and_two_dispatchers_share_the_airline(login, server, day):
    sup = login("supervisor")
    name = f"Air {uuid.uuid4().hex[:6]}"
    (prefix,) = _new_airline(sup, name)
    again = {"name": name, "prefixes": ["QQ" + prefix[-1]]}
    assert sup.http.post("/api/admin/airlines", json=again).status_code == 409

    a, b = _new_dispatcher(sup, server, name), _new_dispatcher(sup, server, name)
    http_a, http_b = _login(server, a["username"]), _login(server, b["username"])

    bid = http_a.post(
        "/api/reservations",
        json={
            "requestId": str(uuid.uuid4()),
            "standId": "114",
            "registration": "CS-ABC",
            "flightNumber": f"{prefix}100",
            "origin": "LEMD",
            "aircraftType": "A320",
            "start": (day + 8 * H).isoformat(),
            "end": (day + 10 * H).isoformat(),
            "handler": None,
        },
    )
    assert bid.status_code == 201, bid.text
    assert bid.json()["company"] == name

    # The request shows who made it, and the colleague sees it as the airline's own flight.
    listed = http_b.get("/api/reservations").json()
    mine = [r for r in listed if r["flightNumber"] == f"{prefix}100"][0]
    assert mine["company"] == name and mine["requestedBy"] == a["name"]

    # ANA removes it: BOTH dispatchers of the airline get the notice, other airlines do not.
    assert login("ana").http.delete(f"/api/reservations/{bid.json()['id']}").status_code == 204
    assert len(http_a.get("/api/notices").json()) == 1
    assert len(http_b.get("/api/notices").json()) == 1
    assert login("tap").http.get("/api/notices").json() == []


def test_dispatcher_cannot_bid_for_another_airline_request_id(login, server, day):
    sup = login("supervisor")
    tap = login("tap")
    rid = str(uuid.uuid4())
    assert tap.bid("114", start=day + 8 * H, request_id=rid).status_code == 201
    other = _new_dispatcher(sup, server, "easyJet")
    http = _login(server, other["username"])
    r = http.post(
        "/api/reservations",
        json={
            "requestId": rid,
            "standId": "115",
            "registration": "G-UZHA",
            "flightNumber": "U2100",
            "origin": "EGKK",
            "aircraftType": "A320",
            "start": (day + 8 * H).isoformat(),
            "end": (day + 10 * H).isoformat(),
            "handler": None,
        },
    )
    assert r.status_code == 400


def test_account_validation(login, server):
    sup = login("supervisor")
    base = {"name": "Teste", "role": "despachante", "company": "TAP"}
    post = lambda **kw: sup.http.post("/api/admin/users", json={**base, "password": PASSWORD, **kw})  # noqa: E731

    assert post(username="x" + uuid.uuid4().hex[:6], password="short").status_code == 400
    assert post(username="bad name!").status_code == 400
    assert post(username="x" + uuid.uuid4().hex[:6], company="No Such Air").status_code == 400
    assert post(username="x" + uuid.uuid4().hex[:6], company=None).status_code == 400
    assert post(username="x" + uuid.uuid4().hex[:6], role="ana").status_code == 400  # ana has no airline
    # base has company TAP: a controller has none.
    assert post(username="x" + uuid.uuid4().hex[:6], role="controlador").status_code == 400
    assert post(username="tap").status_code == 409  # taken


def test_disabled_account_is_locked_out_at_once_and_can_come_back(login, server):
    sup = login("supervisor")
    acc = _new_dispatcher(sup, server, "TAP")
    http = _login(server, acc["username"])
    assert http.get("/api/auth/me").status_code == 200

    assert sup.http.patch(f"/api/admin/users/{acc['id']}", json={"active": False}).status_code == 200
    assert http.get("/api/auth/me").status_code == 401  # the old token stops working
    r = httpx.post(f"{server}/api/auth/login", json={"username": acc["username"], "password": FINAL})
    assert r.status_code == 401

    assert sup.http.patch(f"/api/admin/users/{acc['id']}", json={"active": True}).status_code == 200
    _login(server, acc["username"], FINAL)


def test_password_reset(login, server):
    sup = login("supervisor")
    acc = _new_dispatcher(sup, server, "TAP")
    new = "another-long-password-42"
    assert sup.http.patch(f"/api/admin/users/{acc['id']}", json={"password": "short"}).status_code == 400
    assert sup.http.patch(f"/api/admin/users/{acc['id']}", json={"password": new}).status_code == 200
    assert (
        httpx.post(
            f"{server}/api/auth/login", json={"username": acc["username"], "password": PASSWORD}
        ).status_code
        == 401
    )
    _login(server, acc["username"], new)


def test_supervisor_cannot_touch_itself(login):
    sup = login("supervisor")
    users = {u["username"]: u for u in sup.http.get("/api/admin/users").json()}
    me = f"/api/admin/users/{users['supervisor']['id']}"
    assert sup.http.patch(me, json={"active": False}).status_code == 404


def _new_account(sup: Client, role: str, company: str | None) -> httpx.Response:
    username = f"u{uuid.uuid4().hex[:8]}"
    return sup.http.post(
        "/api/admin/users",
        json={
            "username": username,
            "name": f"Conta {role}",
            "role": role,
            "company": company,
            "password": PASSWORD,
        },
    )


def test_supervisor_creates_controller_and_handler_accounts(login, server, day):
    sup = login("supervisor")
    atc = _new_account(sup, "controlador", None)
    assert atc.status_code == 201 and atc.json()["role"] == "controlador"
    handler = _new_account(sup, "handler", "Portway")
    assert handler.status_code == 201 and handler.json()["company"] == "Portway"

    # The new handler sees only Portway's requests, like the seeded one.
    login("tap").bid("114", start=day + 8 * H, flight="TP1", handler="Portway")
    login("tap").bid("115", start=day + 8 * H, flight="TP2", handler="Menzies")
    seen = _login(server, handler.json()["username"]).get("/api/reservations").json()
    assert [r["handler"] for r in seen] == ["Portway"]

    # Managed like any other account: disable locks the person out.
    url = f"/api/admin/users/{handler.json()['id']}"
    assert sup.http.patch(url, json={"active": False}).status_code == 200
    assert _raw_login(server, handler.json()["username"], FINAL).status_code == 401


def test_account_company_rules_per_role(login):
    sup = login("supervisor")
    assert _new_account(sup, "handler", None).status_code == 400
    assert _new_account(sup, "handler", "Nobody Handling").status_code == 400
    assert _new_account(sup, "handler", "TAP").status_code == 400  # an airline is not a handler
    assert _new_account(sup, "controlador", "TAP").status_code == 400
    assert _new_account(sup, "ana_supervisor", None).status_code == 400  # supervisors come from the seed


def test_handling_companies_are_managed_by_the_supervisor(login):
    sup = login("supervisor")
    names = [h["name"] for h in sup.http.get("/api/admin/handling-companies").json()]
    for name in ("Menzies", "Portway", "Omni Handling", "Safeport", "Execujet", "Gestavia", "Blue Aviation"):
        assert name in names
    name = f"Handling {uuid.uuid4().hex[:6]}"
    body = {"name": name, "lightAircraftOnly": True}
    created = sup.http.post("/api/admin/handling-companies", json=body)
    assert created.status_code == 201 and created.json()["lightAircraftOnly"] is True
    assert sup.http.post("/api/admin/handling-companies", json=body).status_code == 409
    assert login("ana").http.post("/api/admin/handling-companies", json=body).status_code == 403
    # Every role sees the list it picks from, with the licence scope.
    listed = {h["name"]: h for h in login("tap").http.get("/api/handlers").json()}
    assert listed[name]["lightAircraftOnly"] is True and listed["Menzies"]["lightAircraftOnly"] is False


def test_supervisor_oversees_everything_an_ana_operator_does(login, day):
    tap, atc, sup = login("tap"), login("atc"), login("supervisor")
    res = tap.bid("114", start=day + 8 * H).json()
    assert atc.http.post("/api/reports", json={"reservationId": res["id"], "text": "x"}).status_code == 201
    assert [r["text"] for r in sup.http.get("/api/reports").json()] == ["x"]
    assert sup.http.delete(f"/api/reservations/{res['id']}").status_code == 204
    # but a supervisor does not make reservations
    assert sup.bid("115", start=day + 8 * H).status_code == 403


def test_changes_are_audited(login, server):
    sup = login("supervisor")
    name = f"Audit {uuid.uuid4().hex[:6]}"
    (prefix,) = _new_airline(sup, name)
    acc = _new_dispatcher(sup, server, name)
    sup.http.patch(f"/api/admin/users/{acc['id']}", json={"active": False})
    log = sup.http.get("/api/admin/audit").json()
    actions = [(e["action"], e["detail"]) for e in log if e["username"] == "supervisor"]
    assert ("airline_created", f"{name} ({prefix})") in actions
    assert ("user_disabled", acc["username"]) in actions
    assert any(a == "user_created" and acc["username"] in d for a, d in actions)


def test_airline_list_counts_dispatchers(login, server):
    sup = login("supervisor")
    name = f"Count {uuid.uuid4().hex[:6]}"
    _new_airline(sup, name)
    a, _b = _new_dispatcher(sup, server, name), _new_dispatcher(sup, server, name)
    sup.http.patch(f"/api/admin/users/{a['id']}", json={"active": False})
    row = [x for x in sup.http.get("/api/admin/airlines").json() if x["name"] == name][0]
    assert (row["dispatchers"], row["activeDispatchers"]) == (2, 1)


def test_supervisor_removes_an_airline(login, server, day):
    sup = login("supervisor")
    name = f"Gone {uuid.uuid4().hex[:6]}"
    (prefix,) = _new_airline(sup, name)
    account = _new_dispatcher(sup, server, name)
    http = _login(server, account["username"])
    bid = http.post(
        "/api/reservations",
        json={
            "requestId": str(uuid.uuid4()),
            "standId": "114",
            "registration": "CS-RMV",
            "flightNumber": f"{prefix}1",
            "origin": "LEMD",
            "aircraftType": "A320",
            "start": (day + 8 * H).isoformat(),
            "end": (day + 10 * H).isoformat(),
            "handler": None,
        },
    )
    assert bid.status_code == 201, bid.text
    url = f"/api/admin/airlines/{name}"
    assert login("ana").http.delete(url).status_code == 403
    assert sup.http.delete(url).status_code == 409  # still has an upcoming allocation

    assert login("ana").http.delete(f"/api/reservations/{bid.json()['id']}").status_code == 204
    assert sup.http.delete(url).status_code == 204
    assert sup.http.delete(url).status_code == 404
    assert name not in [a["name"] for a in sup.http.get("/api/admin/airlines").json()]
    # Its dispatcher is locked out and cannot be re-enabled; its prefix is free again.
    assert _raw_login(server, account["username"], FINAL).status_code == 401
    again = sup.http.patch(f"/api/admin/users/{account['id']}", json={"active": True})
    assert again.status_code == 409
    _new_airline(sup, f"New {uuid.uuid4().hex[:6]}", prefix)
    actions = [e["action"] for e in sup.http.get("/api/admin/audit").json()[:3]]
    assert "airline_removed" in actions


def test_supervisor_removes_a_handling_company(login, server, day):
    sup = login("supervisor")
    name = f"Handling {uuid.uuid4().hex[:6]}"
    assert sup.http.post("/api/admin/handling-companies", json={"name": name}).status_code == 201
    handler = _new_account(sup, "handler", name).json()
    url = f"/api/admin/handling-companies/{name}"

    past = login("tap").bid("114", start=day + 8 * H, flight="TP1", handler=name)
    assert past.status_code == 201, past.text
    assert sup.http.delete(url).status_code == 409
    assert login("ana").http.delete(f"/api/reservations/{past.json()['id']}").status_code == 204

    assert sup.http.delete(url).status_code == 204
    assert name not in [h["name"] for h in login("tap").http.get("/api/handlers").json()]
    assert login("tap").bid("115", start=day + 8 * H, flight="TP2", handler=name).status_code == 400
    # The removed request still names the company it was addressed to.
    listed = login("ana").http.get("/api/reservations").json()
    assert [r["handler"] for r in listed if r["id"] == past.json()["id"]] == [name]
    assert _raw_login(server, handler["username"], PASSWORD).status_code == 401
