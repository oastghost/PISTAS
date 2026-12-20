# 05_Artefactos

| Artefacto | O que é |
|---|---|
| `apresentacao_final.pdf` | Apresentação final, tal como foi apresentada a 18/12/2026 (12 diapositivos, exportados do PowerPoint) |
| `PISTAS_Apresentacao_Final.pptx` | O original da apresentação, em PowerPoint |
| `base_de_dados/esquema.sql` | Esquema final da base de dados (sem dados), exportado do cluster depois das migrações 001 a 011 |
| `ferramentas/build_docs.py` | Gera o relatório final (`01_Memoria_Descritiva/relatorio.pdf`) e as figuras de resultados |
| `ferramentas/screenshots.py` | Preenche o sistema com um dia simulado e tira as capturas de `02_Imagens/`, incluindo o modo só de consulta (mata 2 nós e volta a ligá-los) |
| `ferramentas/edge.py` | Pequeno cliente DevTools para o Microsoft Edge em modo headless, usado pelos dois scripts |

O código da aplicação (entrada, frontends, balanceadores, backend, migrações, Docker Compose) está em [`../app`](../app),
e o repositório Git em https://github.com/oastghost/PISTAS. Os diagramas (PNG, SVG e fontes Mermaid) estão em
`../04_Documentacao_Tecnica/diagramas/`. Os logótipos estão em `../app/frontend/public/`.

Para regenerar tudo, com o sistema completo a correr:

```bash
app/backend/.venv/Scripts/python 05_Artefactos/ferramentas/screenshots.py
app/backend/.venv/Scripts/python 05_Artefactos/ferramentas/build_docs.py
```
