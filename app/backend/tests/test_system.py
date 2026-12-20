"""The supervisor's system view (app/system.py)."""


def test_only_the_supervisor_sees_the_system(login):
    for who in ("tap", "ana", "atc", "menzies"):
        assert login(who).http.get("/api/admin/system").status_code == 403, who
    r = login("supervisor").http.get("/api/admin/system")
    assert r.status_code == 200, r.text
    tiers = {t["key"]: t for t in r.json()["tiers"]}
    assert list(tiers) == ["entrance", "frontend", "gateway", "backend", "database"]
    # Outside Docker there is no entrance, frontend or load balancer, and the backend is not backend1-3.
    assert tiers["entrance"]["path"] is None
    assert tiers["frontend"]["path"] is None and tiers["gateway"]["path"] is None
    # The database node this request used is named, and the single dev database answers.
    db = tiers["database"]
    assert db["path"] in [n["name"] for n in db["nodes"]]
    assert {n["status"] for n in db["nodes"]} == {"up"}
