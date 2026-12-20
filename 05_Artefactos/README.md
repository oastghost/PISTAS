# 05_Artefactos

| Artefacto | O que é |
|---|---|
| `apresentacao_final.pdf` | Suporte visual da apresentação e defesa final (14 diapositivos, 16:9) |
| `base_de_dados/esquema.sql` | Esquema final da base de dados (sem dados), exportado do cluster depois das migrações 001 a 010 |
| `ferramentas/build_docs.py` | Gera o relatório final (`01_Memoria_Descritiva/relatorio.pdf`), a apresentação e as figuras de resultados |
| `ferramentas/screenshots.py` | Preenche o sistema com um dia simulado e tira as capturas de `02_Imagens/` |
| `ferramentas/slides.html` | Fonte da apresentação |
| `ferramentas/edge.py` | Pequeno cliente DevTools para o Microsoft Edge em modo headless, usado pelos dois scripts |

O código da aplicação (frontend, balanceadores, backend, migrações, Docker Compose) está em [`../app`](../app),
e o repositório Git em https://github.com/oastghost/PISTAS. Os diagramas (PNG, SVG e fontes Mermaid) estão em
`../04_Documentacao_Tecnica/diagramas/`. Os logótipos estão em `../app/frontend/public/`.

Para regenerar tudo, com o sistema completo a correr:

```bash
app/backend/.venv/Scripts/python 05_Artefactos/ferramentas/screenshots.py
app/backend/.venv/Scripts/python 05_Artefactos/ferramentas/build_docs.py
```
