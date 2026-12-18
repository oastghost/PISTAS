"""Behaviour of the reservation rules and the roles."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pymysql

from app.db import connect

H = timedelta(hours=1)


def _count(sql: str, *args) -> int:
    conn = connect(autocommit=True)
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args)
            return list(cur.fetchone().values())[0]
    finally:
        conn.close()


# T3: 20 simultaneous requests for the same stand and time, exactly 1 approved.
def test_t3_twenty_simultaneous_bids_one_wins(login, day):
    tap, easyjet = login("tap"), login("easyjet")
    clients = [tap, easyjet] * 10

    def go(i: int) -> int:
        return (
            clients[i]
            .bid("114", start=day + 8 * H, flight=f"{'TP' if i % 2 == 0 else 'EZY'}{i:03d}")
            .status_code
        )

    with ThreadPoolExecutor(max_workers=20) as pool:
        codes = list(pool.map(go, range(20)))

    assert codes.count(201) == 1, codes
    assert codes.count(409) == 19, codes
    assert _count("SELECT COUNT(*) FROM reservation WHERE stand_id = '114'") == 1
    assert _count("SELECT COUNT(*) FROM stand_block WHERE stand_id = '114'") == 1


# T4: the same request id sent twice creates one reservation and returns the first result.
def test_t4_same_request_id_twice_one_reservation(login, day):
    tap = login("tap")
    rid = str(uuid.uuid4())
    first = tap.bid("114", start=day + 8 * H, request_id=rid)
    second = tap.bid("114", start=day + 8 * H, request_id=rid)
    assert first.status_code == 201 and second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    assert _count("SELECT COUNT(*) FROM reservation") == 1


def test_t4_same_request_id_sent_concurrently(login, day):
    tap = login("tap")
    rid = str(uuid.uuid4())
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(lambda _: tap.bid("114", start=day + 8 * H, request_id=rid), range(10)))
    assert {r.status_code for r in results} == {201}
    assert len({r.json()["id"] for r in results}) == 1
    assert _count("SELECT COUNT(*) FROM reservation") == 1


def test_overlap_refused_adjacent_after_gap_accepted(login, day):
    tap = login("tap")
    assert tap.bid("114", start=day + 8 * H, hours=2).status_code == 201  # 08:00-10:00
    assert tap.bid("114", start=day + 9 * H, hours=2).status_code == 409  # overlaps
    assert tap.bid("114", start=day + 10 * H, hours=1).status_code == 409  # inside 30 min gap
    assert tap.bid("114", start=day + 10 * H + timedelta(minutes=30)).status_code == 201
    assert tap.bid("115", start=day + 8 * H).status_code == 201  # other stand


def test_database_rejects_overlap_even_if_python_checks_are_bypassed(login, day):
    tap = login("tap")
    rid = tap.bid("114", start=day + 8 * H).json()["id"]
    conn = connect(autocommit=True)
    try:
        with conn.cursor() as cur:
            try:
                cur.execute(
                    "INSERT INTO stand_block (reservation_id, stand_id, occupied_from, occupied_to) "
                    "VALUES (%s, '114', '2030-06-15 09:00:00', '2030-06-15 11:00:00')",
                    (rid,),
                )
                raise AssertionError("overlapping block was accepted")
            except pymysql.IntegrityError as exc:
                assert exc.args[0] == 1062
    finally:
        conn.close()


def test_aircraft_must_fit_the_stand(login, day):
    tap = login("tap")
    resp = tap.bid("108", start=day + 8 * H, aircraft="A320")  # stand 108 is ATR72 only
    assert resp.status_code == 409
    assert resp.json()["code"] == "STAND_TOO_SMALL"
    assert tap.bid("108", start=day + 8 * H, aircraft="ATR72").status_code == 201


# The AI module decides the refusal and sends the alternatives in the same answer.
def test_refusal_says_why_and_proposes_free_compatible_stands(login, day):
    tap = login("tap")
    assert tap.bid("114", start=day + 8 * H).status_code == 201
    resp = tap.bid("114", start=day + 8 * H, flight="TP2")
    assert resp.status_code == 409
    body = resp.json()
    assert body["code"] == "STAND_UNAVAILABLE" and body["violated"] == ["OCCUPIED"]
    ids = [s["id"] for s in body["alternatives"]]
    assert ids == ["115", "116", "117", "126", "209"]  # same apron first, then the tightest fit
    assert body["alternatives"][0]["maxWingspanM"] == 38.05  # same shape as GET /api/stands
    assert _count("SELECT COUNT(*) FROM reservation") == 1  # the refusal wrote nothing
    assert tap.bid(ids[0], start=day + 8 * H, flight="TP2").status_code == 201


def test_refusal_reports_every_broken_rule_at_once(login, day):
    tap, ana = login("tap"), login("ana")
    res = tap.bid("114", start=day + 8 * H, registration="CS-TNP").json()
    assert ana.http.delete(f"/api/reservations/{res['id']}").status_code == 204
    assert login("easyjet").bid("114", start=day + 8 * H, flight="U21").status_code == 201
    body = tap.bid("114", start=day + 8 * H, registration="CS-TNP").json()
    assert body["violated"] == ["OCCUPIED", "REMOVED_BY_ANA"]
    assert "não está disponível" in body["message"] and "retirado" in body["message"]
    assert "114" not in [s["id"] for s in body["alternatives"]]


def test_too_small_stand_gets_alternatives_that_fit(login, day):
    body = login("tap").bid("104", start=day + 8 * H, aircraft="B77W").json()
    assert body["code"] == "STAND_TOO_SMALL" and body["violated"] == ["TOO_SMALL"]
    assert body["alternatives"] and all(s["maxWingspanM"] >= 64.8 for s in body["alternatives"])


def test_if_the_ai_module_fails_nothing_is_written(login, day, monkeypatch):
    def broken(*_):
        raise RuntimeError("module failure")

    tap = login("tap")
    monkeypatch.setattr("app.stand_request.verify", broken)
    assert tap.bid("114", start=day + 8 * H).status_code == 500
    assert _count("SELECT COUNT(*) FROM reservation") == 0
    assert _count("SELECT COUNT(*) FROM stand_block") == 0


def test_ana_removal_writes_notice_and_frees_the_stand_in_one_step(login, day):
    tap, ana = login("tap"), login("ana")
    res = tap.bid("114", start=day + 8 * H, flight="TP5", registration="CS-TNP", handler="Menzies").json()

    assert ana.http.delete(f"/api/reservations/{res['id']}").status_code == 204

    notices = tap.http.get("/api/notices").json()
    assert len(notices) == 1
    assert "CS-TNP" in notices[0]["message"] and "913 560 661" in notices[0]["message"]
    assert _count("SELECT COUNT(*) FROM stand_block WHERE stand_id = '114'") == 0
    assert _count("SELECT COUNT(*) FROM audit_log WHERE action = 'ana_removal'") == 1
    # Remembered per aircraft, with the arrival flight kept as information.
    sql = "SELECT COUNT(*) FROM removed_assignment WHERE registration = 'CS-TNP' AND flight_number = 'TP5'"
    assert _count(sql) == 1
    # The stand is free for someone else, but the flight cannot return to it.
    assert login("easyjet").bid("114", start=day + 8 * H, flight="U21").status_code == 201
    again = tap.bid("114", start=day + 12 * H, flight="TP5", registration="CS-TNP")
    assert again.status_code == 409 and again.json()["code"] == "STAND_UNAVAILABLE"


def test_removing_twice_is_not_found(login, day):
    tap, ana = login("tap"), login("ana")
    res = tap.bid("114", start=day + 8 * H).json()
    assert ana.http.delete(f"/api/reservations/{res['id']}").status_code == 204
    assert ana.http.delete(f"/api/reservations/{res['id']}").status_code == 404


def test_roles_are_enforced_by_the_backend(login, day):
    tap, ana, atc, menzies = login("tap"), login("ana"), login("atc"), login("menzies")
    res = tap.bid("114", start=day + 8 * H, handler="Menzies").json()

    assert ana.bid("115", start=day + 8 * H).status_code == 403  # ANA cannot reserve
    assert atc.bid("115", start=day + 8 * H).status_code == 403  # controller cannot
    assert menzies.bid("115", start=day + 8 * H).status_code == 403  # handler cannot
    assert tap.http.delete(f"/api/reservations/{res['id']}").status_code == 403
    assert atc.http.delete(f"/api/reservations/{res['id']}").status_code == 403
    assert menzies.http.delete(f"/api/reservations/{res['id']}").status_code == 403
    assert tap.http.post("/api/reports", json={"reservationId": res["id"], "text": "x"}).status_code == 403
    assert ana.http.get("/api/notices").status_code == 403


def test_controller_report_reaches_ana(login, day):
    tap, atc, ana = login("tap"), login("atc"), login("ana")
    res = tap.bid("114", start=day + 8 * H).json()
    created = atc.http.post("/api/reports", json={"reservationId": res["id"], "text": "Obstrução"})
    assert created.status_code == 201
    reports = ana.http.get("/api/reports").json()
    assert [r["text"] for r in reports] == ["Obstrução"]
    assert reports[0]["decision"] is None
    assert login("tap").http.get("/api/reports").status_code == 403


def _report(atc, reservation_id: str, text: str = "Obstrução") -> str:
    return atc.http.post("/api/reports", json={"reservationId": reservation_id, "text": text}).json()["id"]


def test_ana_removes_a_reported_allocation(login, day):
    tap, atc, ana = login("tap"), login("atc"), login("ana")
    res = tap.bid("114", start=day + 8 * H, registration="CS-TNP").json()
    report_id = _report(atc, res["id"])

    r = ana.http.post(f"/api/reports/{report_id}/decision", json={"decision": "removed"})
    assert r.status_code == 200
    assert r.json()["decision"] == "removed" and r.json()["decidedBy"] and r.json()["decidedAt"]
    # Same effect as a direct removal: the stand is free and the airline is told.
    assert _count("SELECT COUNT(*) FROM stand_block WHERE stand_id = '114'") == 0
    assert "CS-TNP" in tap.http.get("/api/notices").json()[0]["message"]
    assert _count("SELECT COUNT(*) FROM audit_log WHERE action = 'report_removed'") == 1
    # The controller sees the outcome.
    assert atc.http.get("/api/reports").json()[0]["decision"] == "removed"


def test_ana_keeps_a_reported_allocation(login, day):
    tap, atc, ana = login("tap"), login("atc"), login("ana")
    res = tap.bid("114", start=day + 8 * H).json()
    report_id = _report(atc, res["id"])

    r = ana.http.post(f"/api/reports/{report_id}/decision", json={"decision": "kept"})
    assert r.status_code == 200 and r.json()["decision"] == "kept"
    assert _count("SELECT COUNT(*) FROM stand_block WHERE stand_id = '114'") == 1
    assert tap.http.get("/api/notices").json() == []


def test_report_is_decided_once_and_only_by_ana(login, day):
    tap, atc, ana = login("tap"), login("atc"), login("ana")
    res = tap.bid("114", start=day + 8 * H).json()
    report_id = _report(atc, res["id"])
    url = f"/api/reports/{report_id}/decision"

    assert atc.http.post(url, json={"decision": "kept"}).status_code == 403  # read only
    assert tap.http.post(url, json={"decision": "kept"}).status_code == 403
    assert ana.http.post(url, json={"decision": "maybe"}).status_code == 400
    assert ana.http.post(url, json={"decision": "kept"}).status_code == 200
    again = ana.http.post(url, json={"decision": "removed"})
    assert again.status_code == 409 and again.json()["code"] == "CONFLICT"
    assert _count("SELECT COUNT(*) FROM stand_block WHERE stand_id = '114'") == 1
    missing = f"/api/reports/{uuid.uuid4()}/decision"
    assert ana.http.post(missing, json={"decision": "kept"}).status_code == 404


def test_two_reports_on_one_allocation_both_removable(login, day):
    tap, atc, ana = login("tap"), login("atc"), login("ana")
    res = tap.bid("114", start=day + 8 * H).json()
    first, second = _report(atc, res["id"]), _report(atc, res["id"], "Outra vez")
    assert ana.http.post(f"/api/reports/{first}/decision", json={"decision": "removed"}).status_code == 200
    # The allocation is already gone; the second report is closed without a second notice.
    assert ana.http.post(f"/api/reports/{second}/decision", json={"decision": "removed"}).status_code == 200
    assert len(tap.http.get("/api/notices").json()) == 1


def test_handler_only_sees_its_own_requests(login, day):
    tap, menzies = login("tap"), login("menzies")
    tap.bid("114", start=day + 8 * H, flight="TP1", handler="Menzies")
    tap.bid("115", start=day + 8 * H, flight="TP2", handler="Portway")
    tap.bid("116", start=day + 8 * H, flight="TP3")
    seen = menzies.http.get("/api/reservations").json()
    assert [r["flightNumber"] for r in seen] == ["TP1"]
    assert len(tap.http.get("/api/reservations").json()) == 3


def test_authentication_required_and_login_rules(server, login):
    import httpx

    anon = httpx.Client(base_url=server)
    assert anon.get("/api/reservations").status_code == 401
    assert anon.get("/health").status_code == 200
    bad = anon.post("/api/auth/login", json={"username": "tap", "password": "wrong"})
    assert bad.status_code == 401 and bad.json()["code"] == "INVALID_CREDENTIALS"
    assert _count("SELECT COUNT(*) FROM audit_log WHERE action = 'login_failed'") == 1
    login("tap")
    assert _count("SELECT COUNT(*) FROM audit_log WHERE action = 'login'") == 1
    forged = httpx.Client(base_url=server, headers={"Authorization": "Bearer not.a.token"})
    assert forged.get("/api/reservations").status_code == 401


def test_input_is_validated(login, day):
    tap = login("tap")
    assert tap.bid("999", start=day + 8 * H).status_code == 400  # unknown stand
    assert tap.bid("114", start=day + 8 * H, aircraft="XXXX").status_code == 400  # unknown type
    assert tap.bid("114", start=day + 8 * H, flight="bad flight!").status_code == 400
    assert tap.bid("114", start=day + 8 * H, hours=-1).status_code == 400
    assert tap.bid("114", start=day + 8 * H, handler="Nobody").status_code == 400
    assert tap.bid("114", start=day + 8 * H, request_id="not-a-uuid").status_code == 400
    assert _count("SELECT COUNT(*) FROM reservation") == 0


def test_registration_and_origin_are_stored_and_validated(login, day):
    tap = login("tap")
    ok = tap.bid("114", start=day + 8 * H, flight="TP1234", registration="cs-tnp", origin="lppr")
    assert ok.status_code == 201, ok.text
    body = ok.json()
    assert (body["registration"], body["origin"], body["flightNumber"]) == ("CS-TNP", "LPPR", "TP1234")
    for bad in [{"registration": "!!"}, {"registration": "A"}, {"origin": "LIS"}, {"origin": "L3MD"}]:
        assert tap.bid("115", start=day + 8 * H, **bad).status_code == 400, bad


def test_ana_removal_is_remembered_per_aircraft_not_per_flight_number(login, day):
    tap, ana = login("tap"), login("ana")
    res = tap.bid("114", start=day + 8 * H, flight="TP5", registration="CS-TNP").json()
    assert ana.http.delete(f"/api/reservations/{res['id']}").status_code in (200, 204)
    # Same aircraft, different arrival flight number: still refused on that stand.
    same_aircraft = tap.bid("114", start=day + 12 * H, flight="TP9", registration="CS-TNP")
    assert same_aircraft.status_code == 409
    # Another aircraft may take it.
    assert tap.bid("114", start=day + 12 * H, flight="TP5", registration="CS-TNQ").status_code == 201


def test_dispatcher_can_dismiss_notices_and_only_for_themselves(login, day):
    tap, tap2, ana = login("tap"), login("tap2"), login("ana")
    for i, stand in enumerate(["114", "115"]):
        res = tap.bid(stand, start=day + 8 * H, flight=f"TP{i + 1}").json()
        assert ana.http.delete(f"/api/reservations/{res['id']}").status_code == 204
    first, second = tap.http.get("/api/notices").json()
    assert tap.http.post(f"/api/notices/{first['id']}/dismiss").status_code == 204
    assert [n["id"] for n in tap.http.get("/api/notices").json()] == [second["id"]]
    assert len(tap2.http.get("/api/notices").json()) == 2  # a colleague still sees both
    assert login("easyjet").http.post(f"/api/notices/{second['id']}/dismiss").status_code == 404
    assert tap.http.post("/api/notices/dismiss").status_code == 204
    assert tap.http.get("/api/notices").json() == []


def test_light_aircraft_handlers_only_take_light_aircraft(login, day):
    tap = login("tap")
    airliner = tap.bid("114", start=day + 8 * H, flight="TP1", aircraft="A320", handler="Omni Handling")
    assert airliner.status_code == 400 and "10 t" in airliner.json()["message"]
    jet = tap.bid("114", start=day + 8 * H, flight="TP2", aircraft="FA7X", handler="Omni Handling")
    assert jet.status_code == 201, jet.text
    # Airliner handlers take any aircraft.
    other = tap.bid("115", start=day + 8 * H, flight="TP3", aircraft="FA7X", handler="Menzies")
    assert other.status_code == 201
    types = {a["code"]: a["light"] for a in tap.http.get("/api/aircraft-types").json()}
    assert types["FA7X"] and types["C56X"] and not types["A320"] and not types["CRJ2"]
