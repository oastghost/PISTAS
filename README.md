# A PISTAS: Plataforma Inteligente de Stands Tolerante a Avarias do Sudeis

**Título do projeto:** A PISTAS: Plataforma Inteligente de Stands Tolerante a Avarias do Sudeis

**Ano letivo:** 2026/2027

**Semestre:** 5.º semestre

**Curso(s) envolvidos:** Licenciatura em Engenharia Informática (L-EI)

**Unidades curriculares:** Projeto de Desenvolvimento de Software, Engenharia de Software, Segurança Informática, Sistemas Distribuídos, Inteligência Artificial

**Docentes:** Rui Pascoal e Miguel Boavida (Projeto de Desenvolvimento de Software); Rui Ramos (Engenharia de Software); Sérgio Nunes e Pedro Brandão (Segurança Informática); Pedro Rosa (Sistemas Distribuídos); Samuel Gomes (Inteligência Artificial)

**Estudantes participantes:** Muhammad Sudeis Abdul Latif Sacoor, número de estudante 20241707

**Palavras-chave:** aviação, stands, reservas, sistemas distribuídos, tolerância a faltas, replicação, CSP, inteligência artificial, segurança, cifra, Docker, MariaDB Galera, LPPT

**Tecnologias utilizadas:** React, Vite e TypeScript (frontend, 2 instâncias), nginx (entrada HTTPS e 2 balanceadores de carga), Python e FastAPI (backend, 3 contentores), solver CSP próprio em Python (módulo de IA), MariaDB 11.4 em cluster Galera de 3 nós com cifra em repouso, Argon2id e JWT, Docker e Docker Compose, pytest, Mermaid, Git e GitHub

**Resumo curto:** A PISTAS é uma aplicação web para reservar os stands (lugares de estacionamento de aviões) do Aeroporto de Lisboa. O despachante de uma companhia pede um stand para um avião; um solver de satisfação de restrições (CSP) verifica as regras e, se o pedido for recusado, explica porquê e propõe até cinco alternativas. Sem conflito, o pedido é aprovado na hora. A ANA remove alocações e decide os reportes dos controladores, e a companhia é avisada. As empresas de assistência em terra só veem os pedidos dirigidos a elas. A regra principal, nunca haver duas reservas sobrepostas, é garantida pela base de dados, mesmo quando partes do sistema falham. Por trás de um só endereço HTTPS há dois frontends, dois balanceadores, três backends e um cluster de três nós com cifra em repouso; sem maioria, o sistema fica só de consulta. Os testes de faltas T1 a T10 demonstram-no. Projeto individual, com dados reais dos stands.

## Estrutura do repositório

| Pasta | Conteúdo |
|---|---|
| `00_Identificacao/` | `info.md`, metadados do projeto |
| `01_Memoria_Descritiva/` | `memoria.md` e o relatório final em PDF (`relatorio.pdf`) |
| `02_Imagens/` | Capturas da aplicação, resultados e diagramas principais (≥ 3000 px) |
| `03_Videos/` | Vídeos (não aplicável nesta entrega) |
| `04_Documentacao_Tecnica/` | Diagramas UML e de arquitetura (PNG, SVG, Mermaid), modelo de faltas e testes, segurança, módulo de IA |
| `05_Artefactos/` | Apresentação final (PDF), ferramentas que geram as imagens e os PDF, esquema da base de dados |
| `06_Dados_Investigacao/` | Resultados dos testes, medições de desempenho e testes com utilizadores |
| `07_Autorizacoes/` | Não aplicável |
| `app/` | Código: frontend, balanceador, backend, base de dados, Docker Compose (ver `app/README.md`) |

## Arrancar

```bash
cd app
cp .env.example .env          # preencher as palavras-passe, JWT_SECRET e DB_ENCRYPTION_KEY
docker compose up -d --build
```

Abre em https://localhost:8443 (a entrada, que passa a um frontend que responda).
