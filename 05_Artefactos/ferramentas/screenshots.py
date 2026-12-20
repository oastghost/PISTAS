"""Fills the running stack with a realistic day and takes the interface screenshots in 02_Imagens.

    app/backend/.venv/Scripts/python 05_Artefactos/ferramentas/screenshots.py

Needs the full stack (docker compose up) at https://localhost:8443 and SEED_PASSWORD in app/.env. It deletes
the reservations, notices and reports first, so never run it against data you care about.
"""

import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from edge import Edge  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "02_Imagens"
URL = "https://localhost:8443"
ENV = dict(
    line.split("=", 1) for line in (REPO / "app" / ".env").read_text(encoding="utf-8").splitlines()
    if "=" in line and not line.startswith("#")
)
PASSWORD = ENV["SEED_PASSWORD"]
SCALE = 3  # 1440 px wide viewport -> 4320 px images

TOMORROW = (datetime.now(UTC) + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)


def sql(query: str) -> None:
    subprocess.run(
        ["docker", "compose", "exec", "-T", "galera1", "sh", "-c", f'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -e "{query}"'],
        cwd=REPO / "app", check=True, capture_output=True,
    )


def client(user: str) -> httpx.Client:
    c = httpx.Client(base_url=URL, verify=False, timeout=30)
    r = c.post("/api/auth/login", json={"username": user, "password": PASSWORD})
    r.raise_for_status()
    c.headers["Authorization"] = f"Bearer {r.json()['token']}"
    c.token = r.json()["token"]
    return c


def book(c, stand, reg, flight, origin, aircraft, h1, m1, h2, m2, handler=None):
    start = TOMORROW + timedelta(hours=h1, minutes=m1)
    end = TOMORROW + timedelta(hours=h2, minutes=m2)
    r = c.post("/api/reservations", json={
        "requestId": str(uuid.uuid4()), "standId": stand, "registration": reg, "flightNumber": flight,
        "origin": origin, "aircraftType": aircraft, "start": start.isoformat(), "end": end.isoformat(),
        "handler": handler,
    })
    assert r.status_code == 201, r.text
    return r.json()


def fill_day():
    for table in ("notice_read", "notice", "report", "stand_block", "removed_assignment", "reservation"):
        sql(f"DELETE FROM pistas.{table}")
    tap, ezy = client("tap"), client("easyjet")
    tap_rows = [
        ("105", "CS-TNP", "TP1351", "LEMD", "A320", 6, 30, 8, 0, "Menzies"),
        ("106", "CS-TJF", "TP1043", "LFPO", "A321", 7, 15, 8, 45, "Menzies"),
        ("142", "CS-TOV", "TP0218", "SBGR", "A333", 6, 0, 9, 30, "Portway"),
        ("204", "CS-TSV", "TP0236", "KEWR", "B77W", 8, 40, 11, 30, None),
        ("114", "CS-DJF", "TP1960", "LPPR", "E190", 9, 0, 10, 0, None),
        ("107", "CS-TNV", "TP1011", "EGLL", "A320", 10, 20, 11, 40, "Menzies"),
        ("143", "CS-TOW", "TP0088", "SBGL", "A333", 12, 0, 15, 0, "Portway"),
        ("116", "CS-DJG", "TP1922", "LEBL", "E190", 13, 10, 14, 0, None),
    ]
    ezy_rows = [
        ("200", "G-EZWX", "U27611", "EGKK", "A320", 6, 45, 7, 40, "Portway"),
        ("202", "OE-IVK", "EZY8851", "LSGG", "A320", 7, 30, 8, 25, "Portway"),
        ("203", "G-UZHA", "U28427", "EGGW", "A321", 9, 50, 11, 0, None),
        ("205", "OE-LSD", "EZY4492", "LFPG", "A320", 11, 30, 12, 20, "Portway"),
    ]
    made = [book(tap, *r) for r in tap_rows] + [book(ezy, *r) for r in ezy_rows]
    by_reg = {m["registration"]: m for m in made}

    atc, ana = client("atc"), client("ana")
    reports = [
        atc.post("/api/reports", json={"reservationId": by_reg[reg]["id"], "text": text}).json()
        for reg, text in [
            ("CS-TSV", "Stand 204 com obras na linha de reboque; o B777 não consegue sair pelo lado norte."),
            ("G-UZHA", "Aeronave indicada no stand 203 mas o reboque informa que está no 206."),
            ("CS-DJF", "Confirmar o stand: o piloto recebeu o 115 na autorização de rolagem."),
        ]
    ]
    ana.post(f"/api/reports/{reports[2]['id']}/decision", json={"decision": "kept"}).raise_for_status()
    ana.delete(f"/api/reservations/{by_reg['CS-TJF']['id']}").raise_for_status()
    return {"tap": tap, "atc": atc, "ana": ana, "supervisor": client("supervisor"), "menzies": client("menzies")}


def compose(*args: str) -> str:
    out = subprocess.run(["docker", "compose", *args], cwd=REPO / "app", capture_output=True, text=True)
    return out.stdout.strip()


def wait_until(check, seconds: float, what: str):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            if check():
                return
        except httpx.HTTPError:
            pass
        time.sleep(2)
    raise TimeoutError(what)


def health() -> str:
    return httpx.get(URL + "/health", verify=False, timeout=30).json().get("status", "")


def crash_two_nodes():
    for node in ("galera2", "galera3"):
        cid = compose("ps", "-q", node)
        subprocess.run(["docker", "update", "--restart=no", cid], capture_output=True)
        subprocess.run(["docker", "kill", cid], capture_output=True)
    wait_until(lambda: health() == "read_only", 120, "read-only mode")


def restore_nodes():
    for node in ("galera2", "galera3"):
        subprocess.run(["docker", "update", "--restart=unless-stopped", compose("ps", "-q", node)], capture_output=True)
        compose("start", node)
    wait_until(lambda: health() == "ok", 240, "cluster back with quorum")
    print("database nodes back")


def open_as(e: Edge, c, path: str, ready: str):
    e.goto(URL + "/login")
    e.js(f"sessionStorage.setItem('pistas-token', {c.token!r})")
    e.goto(URL + path, f"document.readyState==='complete' && document.body.innerText.includes({ready!r})", 40)
    time.sleep(1.5)


def plan_to_tomorrow(e: Edge):
    """Moves the plan's day picker (aria-label starting with 'Dia') to tomorrow, where the simulated day is."""
    day = TOMORROW.day
    opened = e.js("(() => { const b = [...document.querySelectorAll('button.dtf-date')].find(b => /^Dia/.test(b.getAttribute('aria-label') || '')); if (!b) return false; b.click(); return true })()")
    if not opened:
        return
    time.sleep(0.4)
    e.js(f"[...document.querySelectorAll('.dtf-pop .dtf-day:not(.outside)')].find(d => d.textContent.trim() === '{day}').click()")
    time.sleep(1.2)


def full_shot(e: Edge, name: str):
    plan_to_tomorrow(e)
    height = e.js("Math.ceil(document.documentElement.scrollHeight)")
    e.viewport(1440, max(900, height), SCALE)
    time.sleep(0.8)
    e.shot(OUT / name)
    e.viewport(1440, 900, SCALE)
    print("saved", name)


def clip_shot(e: Edge, name: str, selector: str, scale: float = 6):
    """A screenshot of one element (with a margin), at a scale that gives at least 3000 px."""
    box = e.js(f"(() => {{ const r = document.querySelector({selector!r}).closest('.panel').getBoundingClientRect();"
               "return {x: r.x + scrollX - 12, y: r.y + scrollY - 12, width: r.width + 24, height: r.height + 24} })()")
    height = e.js("Math.ceil(document.documentElement.scrollHeight)")
    e.viewport(1440, max(900, height), 1)
    time.sleep(0.5)
    import base64
    r = e.send("Page.captureScreenshot", format="png", captureBeyondViewport=True, clip={**box, "scale": scale})
    (OUT / name).write_bytes(base64.b64decode(r["data"]))
    e.viewport(1440, 900, SCALE)
    print("saved", name, box)


HELPERS = """
window.$set = (el, value) => {
  const proto = el.tagName === 'SELECT' ? HTMLSelectElement.prototype : HTMLInputElement.prototype
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value)
  el.dispatchEvent(new Event(el.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true }))
}
window.$field = (label) => [...document.querySelectorAll('.field')]
  .find(l => l.textContent.trim().startsWith(label)).querySelector('input, select')
window.$button = (text) => [...document.querySelectorAll('button')].find(b => b.textContent.trim() === text)
"""


def main():
    users = fill_day()
    e = Edge(port=9361, width=1440, height=900)
    try:
        e.viewport(1440, 900, SCALE)
        e.goto(URL + "/login", "!!document.querySelector('input[type=password]')", 40)
        time.sleep(1)
        e.shot(OUT / "01_login.png")
        print("saved 01_login.png")

        open_as(e, users["tap"], "/despachante", "Pedido de stand")
        full_shot(e, "02_despachante_pedido.png")

        # A refused request: stand 105 is taken tomorrow at 07:00 (CS-TNP), so the AI module refuses it,
        # names the broken rule and proposes alternatives.
        e.js(HELPERS)
        e.js("$set($field('Matrícula'), 'CS-TNQ')")
        e.js("$set($field('Voo de chegada'), 'TP1355')")
        e.js("$set($field('Origem'), 'LPFR')")
        e.js("(() => { const i = document.querySelector('input[role=combobox]'); i.focus(); i.click(); $set(i, 'A320') })()")
        e.wait("[...document.querySelectorAll('[role=option]')].some(o => o.textContent.trim().startsWith('A320'))", 10)
        e.js("[...document.querySelectorAll('[role=option]')].find(o => o.textContent.trim().startsWith('A320')).click()")
        e.js("$set($field('Stand pretendido'), '105')")
        e.js("[...document.querySelectorAll('button')].find(b => b.textContent.trim() === 'Amanhã').click()")
        e.js("$set(document.querySelector('[aria-label=\"Chegada ao stand, hora\"]'), '7')")
        e.js("$set(document.querySelector('[aria-label=\"Chegada ao stand, minutos\"]'), '0')")
        e.js("[...document.querySelectorAll('.dtf-quick button')].find(b => b.textContent.trim() === '1 h').click()")
        time.sleep(0.5)
        e.js("$button('Pedir stand').click()")
        e.wait("!!document.querySelector('.alt-list')", 20)
        time.sleep(0.8)
        print("refused:", e.js("document.querySelector('.msg.error')?.innerText"))
        clip_shot(e, "03_despachante_alternativas.png", "form, .panel:has(.alt-list)")

        open_as(e, users["ana"], "/ana", "Revisão do plano")
        full_shot(e, "04_ana_plano_reportes.png")
        open_as(e, users["supervisor"], "/contas", "Contas")
        full_shot(e, "05_supervisor_contas.png")
        open_as(e, users["atc"], "/controlador", "Plano em vigor")
        full_shot(e, "06_controlador.png")
        open_as(e, users["menzies"], "/handler", "Pedidos de assistência")
        full_shot(e, "07_handler.png")

        open_as(e, users["supervisor"], "/sistema", "Por onde passa")
        time.sleep(6)  # one refresh of the node states
        full_shot(e, "15_supervisor_sistema.png")

        # Read-only mode: two database nodes crash, the last one has no quorum. The plan stays visible
        # and every write is refused. The nodes come back afterwards.
        crash_two_nodes()
        try:
            open_as(e, users["ana"], "/ana", "Modo só de consulta")
            full_shot(e, "14_modo_so_consulta.png")
        finally:
            restore_nodes()
    finally:
        e.close()


if __name__ == "__main__":
    main()
