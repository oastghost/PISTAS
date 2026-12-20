# Código da A PISTAS

```
frontend/   React + Vite + TypeScript (fala com o backend em /api; VITE_USE_MOCK=true usa a API simulada)
backend/    FastAPI, regras de reserva, testes
db/         migrações numeradas, dados iniciais (stands do eAIP), spike do Galera
docker-compose.yml       sistema completo: 2 frontends → 2 nginx → 3 backends → cluster Galera de 3 nós
docker-compose.dev.yml   um só nó MariaDB, para desenvolvimento e testes
frontend/Dockerfile      compila o frontend e serve-o por HTTPS (frontend1 e frontend2); passa a API ao nginx
nginx/                   balanceadores internos (nginx, nginx2): limite de logins e repartição pelos 3 backends
```

## Arrancar o sistema completo

```bash
cp .env.example .env          # preencher as palavras-passe, o JWT_SECRET e a DB_ENCRYPTION_KEY
docker compose up -d --build
```

Abre em `https://localhost:8443` (frontend1) ou `https://localhost:8444` (frontend2), com certificados
de desenvolvimento autoassinados. Arrancam 3 nós Galera, o migrate (aplica o esquema e o seed uma
vez), 3 backends, 2 balanceadores nginx e 2 frontends. O caminho é sempre frontend → nginx → backend →
base de dados: os frontends estão na rede `web` com os balanceadores, os balanceadores e os backends na
`app`, os backends e a base de dados na `db`. Só os frontends têm porta publicada. Os dois balanceadores
têm o mesmo nome na rede `web` (`nginx`): o frontend recebe os dois endereços e passa ao outro se um falhar.

Os dados da base de dados estão cifrados em repouso (AES, `db/galera/galera.cnf`) com a chave
`DB_ENCRYPTION_KEY` do `.env`. Perder a chave é perder os dados. Ver `04_Documentacao_Tecnica/seguranca.md`.

```bash
docker compose ps                              # estado
docker compose stop galera2 && docker compose start galera2   # parar e voltar a juntar um nó
```

Se o cluster inteiro tiver parado de repente (por exemplo o Docker Desktop reiniciou), nenhum nó
arranca sozinho, porque nenhum sabe se tem os dados mais recentes. Para recuperar, em `app`:

```powershell
.\db\galera\recover.ps1
docker compose up -d --wait
```

O script encontra o nó mais avançado e arranca o cluster a partir dele. Para o evitar, parar com
`docker compose stop` antes de fechar o Docker. Ver `04_Documentacao_Tecnica/testes-de-faltas.md`.

### Testes de faltas T1 a T10

Param e matam contentores. Só correm com o sistema completo a funcionar e `PISTAS_CLUSTER=1`:

```bash
cd backend
PISTAS_CLUSTER=1 .venv/Scripts/python -m pytest tests/cluster -v -s
```

## Arrancar o backend em desenvolvimento

Precisa de Docker e Python 3.12 ou superior. Em `app`:

```bash
cp .env.example .env          # preencher as palavras-passe e o JWT_SECRET
docker compose -f docker-compose.dev.yml up -d db
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"   # Linux/macOS: .venv/bin/python
.venv/Scripts/python -m app.migrate               # aplica db/migrations
.venv/Scripts/python -m app.seed                  # stands, aeronaves e contas de pessoal
.venv/Scripts/python -m uvicorn app.main:app --port 8000
```

Tipos de aeronave: os 11 de `db/seed/aircraft_types.json` mais os de `db/seed/aircraft_types_extra.json`, gerado por `backend/scripts/import_aircraft.py` a partir de [whatisflying-db](https://github.com/laegsgaardTroels/whatisflying-db) (licença ODbL 1.0). As falhas e os valores errados dessa fonte são corrigidos em `db/seed/aircraft_corrections.json`, com a origem de cada um. Os valores são indicativos, não servem para operação real.

Contas criadas pelo seed (todas com a palavra-passe `SEED_PASSWORD` do `.env`):
`tap`, `tap2`, `easyjet`, `easyjet2` (despachantes), `ana`, `ana2`, `ana3` (operadores ANA), `supervisor` (supervisão ANA: gere companhias, empresas de assistência e contas de despachante, ANA, controlador e assistência em terra), `atc` (controlador), `menzies`, `portway`, `omni`, `safeport`, `execujet`, `gestavia`, `blueaviation` (assistência em terra; as cinco últimas só para aeronaves até 10 t ou 20 lugares, conforme a licença ANAC).
Não existe registo de utilizadores na aplicação.

## Arrancar o frontend

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173, reencaminha /api para o backend na porta 8000
```

Sem backend: `VITE_USE_MOCK=true npm run dev` usa os dados simulados (contas `tap`, `ana`, ... com a
palavra-passe `demo`).

## Testes

Precisam da base de dados a correr. Criam e apagam a base `pistas_test`.

```bash
cd backend
.venv/Scripts/python -m pytest
.venv/Scripts/python -m ruff check .
```

Os testes T3 (20 pedidos em simultâneo, 1 aprovado) e T4 (mesmo identificador duas vezes, 1 reserva)
estão em `backend/tests/test_reservations.py`.

## Regra principal

Um stand nunca tem duas reservas sobrepostas. É garantida pela tabela `stand_block`
(`UNIQUE (stand_id, occupied WITHOUT OVERLAPS)`), não só pelo Python. Ver
`04_Documentacao_Tecnica/spike-sem-sobreposicao.md`.
