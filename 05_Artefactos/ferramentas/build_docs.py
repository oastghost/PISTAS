"""Builds the final report PDF from 01_Memoria_Descritiva/memoria.md, and the presentation PDF from slides.html.

    app/backend/.venv/Scripts/python 05_Artefactos/ferramentas/build_docs.py

Needs Microsoft Edge (headless) and the `websockets` package (in the backend venv). The fault test table in
memoria.md ({{TABELA_FALTAS}}) comes from 06_Dados_Investigacao/medicoes/testes_faltas.json, so the report always
shows the last real run.
"""

import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from edge import Edge  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
MEMORIA = REPO / "01_Memoria_Descritiva" / "memoria.md"
FAULTS = REPO / "06_Dados_Investigacao" / "medicoes" / "testes_faltas.json"

CSS = """
@page { size: A4; margin: 18mm 19mm 18mm 19mm; }
* { -webkit-print-color-adjust: exact; print-color-adjust: exact; box-sizing: border-box; }
body { margin: 0; font: 9.6pt/1.38 "Segoe UI", Helvetica, Arial, sans-serif; color: #1a1a1a; }
p { margin: 0 0 6pt; text-align: justify; }
h1 { font-size: 19pt; color: #0b3a6e; margin: 0 0 8pt; }
h2 { font-size: 13.5pt; color: #0b3a6e; margin: 16pt 0 6pt; padding-bottom: 2pt; border-bottom: 1.2pt solid #0b3a6e; break-after: avoid; }
h3 { font-size: 10.8pt; color: #1f5f99; margin: 11pt 0 4pt; break-after: avoid; }
h2.page { break-before: page; }
ul { margin: 2pt 0 7pt; padding-left: 15pt; } li { margin-bottom: 2.5pt; text-align: justify; }
code { font-family: Consolas, "Courier New", monospace; font-size: 8.4pt; background: #f1f4f8; padding: 0 2pt; border-radius: 2pt; }
table { width: 100%; border-collapse: collapse; font-size: 8pt; line-height: 1.32; margin: 4pt 0 9pt; }
th, td { border: 0.5pt solid #9aa8b8; padding: 3pt 5pt; text-align: left; vertical-align: top; }
th { background: #e6edf5; color: #0b3a6e; }
tr { break-inside: avoid; }
figure { margin: 6pt 0 10pt; break-inside: avoid; text-align: center; }
figure img { max-width: 100%; max-height: 200mm; border: 0.5pt solid #d5dbe3; }
figcaption { font-size: 8pt; font-style: italic; color: #333; margin-top: 3pt; }
.inline-logos img { vertical-align: middle; margin-right: 8pt; }
.cover { height: 255mm; position: relative; text-align: center; break-after: page; }
.cover .ue { position: absolute; left: 0; top: 0; width: 64mm; }
.cover .logo { width: 52mm; margin-top: 42mm; }
.cover .kind { margin-top: 10mm; font-size: 11pt; letter-spacing: .5pt; color: #555; text-transform: uppercase; }
.cover h1 { font-size: 23pt; margin: 6mm 10mm 4mm; line-height: 1.2; }
.cover .sub { font-size: 11pt; color: #333; }
.cover table { width: 150mm; margin: 22mm auto 0; font-size: 9pt; }
.cover td, .cover th { background: none; border: none; border-bottom: 0.5pt solid #c9d3df; padding: 4pt 4pt; }
.cover .date { position: absolute; bottom: 0; width: 100%; font-size: 10pt; color: #333; }
.toc { break-after: page; } .toc h2 { border: none; }
.toc ol { padding-left: 14pt; line-height: 1.75; font-size: 10pt; } .toc ol ol { font-size: 9pt; line-height: 1.6; }
"""


def inline(text: str) -> str:
    """Markdown inline: code, bold, italics, links. HTML img tags pass through."""
    keep = []

    def stash(value):
        keep.append(value)
        return f"\x00{len(keep) - 1}\x00"

    text = re.sub(r"<img [^>]+>", lambda m: stash(m.group(0)), text)
    text = re.sub(r"`([^`]+)`", lambda m: stash(f"<code>{html.escape(m.group(1))}</code>"), text)
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", text)
    text = re.sub(r"(https?://[^\s)<]+)", r'<a href="\1">\1</a>', text)
    return re.sub(r"\x00(\d+)\x00", lambda m: keep[int(m.group(1))], text)


def markdown(md: str, base: Path) -> str:
    lines = md.splitlines()
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        m = re.match(r"!\[[^\]]*\]\(([^)]+)\)", line)
        if m:
            src = (base / m.group(1)).resolve().as_uri()
            caption = ""
            if i + 1 < len(lines) and lines[i + 1].startswith("*"):
                caption = f"<figcaption>{inline(lines[i + 1].strip('*'))}</figcaption>"
                i += 1
            out.append(f'<figure><img src="{src}">{caption}</figure>')
            i += 1
            continue
        h = re.match(r"(#{1,4}) (.*)", line)
        if h:
            level = len(h.group(1))
            out.append(f"<h{level}>{inline(h.group(2))}</h{level}>")
            i += 1
            continue
        if line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                if not re.match(r"\|[\s\-:|]+\|$", lines[i]):
                    rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            head, *body = rows
            out.append("<table><tr>" + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr>")
            out += ["<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in body]
            out.append("</table>")
            continue
        if line.startswith("- "):
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(f"<li>{inline(lines[i][2:])}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue
        if line.startswith("<img"):
            imgs = re.sub(r'src="([^"]+)"', lambda m: f'src="{(base / m.group(1)).resolve().as_uri()}"', line)
            out.append(f'<p class="inline-logos">{imgs}</p>')
            i += 1
            continue
        para = []
        while i < len(lines) and lines[i].strip() and not re.match(r"(#|\||- |!\[|<img)", lines[i]):
            para.append(lines[i])
            i += 1
        out.append(f"<p>{inline(' '.join(para))}</p>")
    return "\n".join(out)


def fault_table() -> str:
    rows = json.loads(FAULTS.read_text(encoding="utf-8"))["tests"]
    md = ["| Id | Falta provocada | Esperado | Resultado |", "|---|---|---|---|"]
    md += [f"| {r['id']} | {r['fault']} | {r['expected']} | {r['result']} |" for r in rows]
    return "\n".join(md)


def report() -> Path:
    md = MEMORIA.read_text(encoding="utf-8").replace("{{TABELA_FALTAS}}", fault_table())
    md = re.sub(r"^<img [^\n]*\n\n# Memória Descritiva\n\n## [^\n]*\n\n(- \*\*[^\n]*\n)+\n\*[^\n]*\*\n", "", md, flags=re.S)
    body = markdown(md, MEMORIA.parent)
    body = body.replace("<h2>1. Contexto", '<h2 class="page">1. Contexto', 1)
    body = body.replace("<h2>5. Imagens", '<h2 class="page">5. Imagens', 1)
    body = body.replace("<h2>Anexos", '<h2 class="page">Anexos', 1)
    toc = "".join(
        f"<li>{html.unescape(re.sub('<[^>]+>', '', t))}</li>" for t in re.findall(r"<h2[^>]*>(.*?)</h2>", body)
    )
    ue = (REPO / "entrega_M3" / "fonte" / "img" / "iade.png").as_uri()
    logo = (REPO / "app" / "frontend" / "public" / "PISTAS_logo.png").as_uri()
    cover = f"""<div class="cover"><img class="ue" src="{ue}">
<img class="logo" src="{logo}"><p class="kind">Relatório final · versão definitiva</p>
<h1>A PISTAS: Plataforma Inteligente de Stands Tolerante a Avarias do Sudeis</h1>
<p class="sub">Reserva de stands no Aeroporto de Lisboa com um sistema distribuído tolerante a faltas</p>
<table>
<tr><th>Estudante</th><td>Muhammad Sudeis Abdul Latif Sacoor, n.º 20241707</td></tr>
<tr><th>Curso</th><td>Licenciatura em Engenharia Informática, 3.º ano, 5.º semestre, 2026/2027</td></tr>
<tr><th>Unidades curriculares</th><td>Projeto de Desenvolvimento de Software, Engenharia de Software, Segurança Informática,
Sistemas Distribuídos, Inteligência Artificial</td></tr>
<tr><th>Docentes</th><td>Rui Pascoal, Miguel Boavida, Rui Ramos, Sérgio Nunes, Pedro Brandão, Pedro Rosa, Samuel Gomes</td></tr>
<tr><th>Repositório</th><td>https://github.com/oastghost/PISTAS</td></tr>
</table><p class="date">3.ª entrega · 20 de dezembro de 2026</p></div>
<div class="toc"><h2>Índice</h2><ol>{toc}</ol></div>"""
    page = HERE / "_relatorio.html"
    page.write_text(
        f'<!doctype html><html lang="pt-PT"><meta charset="utf-8"><title>PISTAS - Relatório final</title>'
        f"<style>{CSS}</style><body>{cover}{body}</body></html>",
        encoding="utf-8",
    )
    out = MEMORIA.parent / "relatorio.pdf"
    render_pdf(page, out, footer=True)
    page.unlink()
    return out


def render_pdf(page: Path, out: Path, footer: bool = False, port: int = 9351) -> None:
    e = Edge(port=port)
    try:
        e.goto(page.as_uri(), "document.readyState==='complete' && [...document.images].every(i => i.complete)", 60)
        opts = {}
        if footer:
            opts = dict(
                displayHeaderFooter=True,
                headerTemplate="<span></span>",
                footerTemplate='<div style="font:7pt Segoe UI,Arial;width:100%;text-align:center;color:#666">'
                'A PISTAS · Relatório final · <span class="pageNumber"></span>/<span class="totalPages"></span></div>',
            )
        e.pdf(out, **opts)
    finally:
        e.close()


FIG_CSS = """
* { box-sizing: border-box; } body { margin: 0; background: #fff; font-family: "Segoe UI", Arial, sans-serif; }
.wrap { padding: 28px 34px; width: 1400px; }
h1 { font-size: 26px; color: #0b3a6e; margin: 0 0 4px; } .sub { color: #555; font-size: 15px; margin: 0 0 16px; }
table { border-collapse: collapse; width: 100%; font-size: 15px; }
th, td { border-bottom: 1px solid #d5dde7; padding: 9px 10px; text-align: left; vertical-align: top; }
th { background: #eef3f9; color: #0b3a6e; }
td.id { font-weight: 700; color: #0b3a6e; white-space: nowrap; } td.ok { color: #13703a; font-weight: 700; white-space: nowrap; }
td.bad { color: #b00020; font-weight: 700; }
pre { background: #0f1b2b; color: #d7e3f4; font: 16px/1.5 Consolas, monospace; padding: 18px 22px; border-radius: 8px; margin: 0; white-space: pre-wrap; }
pre b { color: #7fd48a; font-weight: 600; } pre i { color: #9fb4cf; font-style: normal; }
"""


def figure(html_body: str, out: Path, scale: float = 3.0) -> None:
    page = HERE / "_fig.html"
    page.write_text(f'<!doctype html><meta charset="utf-8"><style>{FIG_CSS}</style><body><div class="wrap">{html_body}</div>',
                    encoding="utf-8")
    e = Edge(port=9352)
    try:
        e.viewport(1400, 800, 1)
        e.goto(page.as_uri())
        h = e.js("Math.ceil(document.querySelector('.wrap').getBoundingClientRect().height)")
        e.viewport(1400, h, scale)
        e.shot(out)
    finally:
        e.close()
        page.unlink()


def fault_figure() -> Path:
    data = json.loads(FAULTS.read_text(encoding="utf-8"))
    rows = "".join(
        f"<tr><td class=id>{html.escape(r['id'])}</td><td>{html.escape(r['fault'])}</td><td>{html.escape(r['result'])}</td>"
        f"<td class={'ok' if r['passed'] else 'bad'}>{'Passou' if r['passed'] else 'Falhou'}</td></tr>"
        for r in data["tests"]
    )
    body = (f"<h1>Testes de faltas T1 a T10 com o código final</h1><p class=sub>{html.escape(data['summary'])}</p>"
            f"<table><tr><th>Id</th><th>Falta provocada</th><th>Resultado observado</th><th>Estado</th></tr>{rows}</table>")
    out = REPO / "02_Imagens" / "09_testes_faltas.png"
    figure(body, out)
    return out


def encryption_figure() -> Path:
    text = (REPO / "06_Dados_Investigacao" / "medicoes" / "cifra_em_repouso.txt").read_text(encoding="utf-8")
    body = ("<h1>Cifra dos dados em repouso nos três nós</h1><p class=sub>Saída real dos comandos de verificação "
            "(06_Dados_Investigacao/medicoes/cifra_em_repouso.txt)</p><pre>" + html.escape(text) + "</pre>")
    out = REPO / "02_Imagens" / "13_cifra_em_repouso.png"
    figure(body, out)
    return out


def slides() -> Path:
    page = HERE / "slides.html"
    out = REPO / "05_Artefactos" / "apresentacao_final.pdf"
    render_pdf(page, out, port=9353)
    return out


if __name__ == "__main__":
    what = sys.argv[1:] or ["figures", "report", "slides"]
    if "figures" in what:
        print("figures:", fault_figure(), encryption_figure())
    if "report" in what:
        print("report:", report())
    if "slides" in what:
        print("slides:", slides())
