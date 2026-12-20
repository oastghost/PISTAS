# Código da A PISTAS

```
frontend/   React + Vite + TypeScript (fala com o backend em /api; VITE_USE_MOCK=true usa a API simulada)
backend/    FastAPI, regras de reserva, testes
db/         migrações numeradas, dados iniciais (stands do eAIP), spike do Galera
docker-compose.yml       sistema completo: entrada → 2 frontends → 2 nginx → 3 backends → cluster Galera de 3 nós
docker-compose.dev.yml   um só nó MariaDB, para desenvolvimento e testes
frontend/Dockerfile      compila o frontend e serve-o por HTTPS (frontend1 e frontend2); passa a API aos 2 nginx
entrada/                 a entrada: um só endereço HTTPS (:8443) à frente dos 2 frontends
nginx/                   balanceador interno (nginx e nginx2): limite de logins e repartição pelos 3 backends
```

## Arrancar o sistema completo

```bash
cp .env.example .env          # preencher as palavras-passe e o JWT_SECRET
docker compose up -d --build
```

Abre em `https://localhost:8443`, com certificados de desenvolvimento autoassinados. Arrancam 3 nós
Galera, o migrate (aplica o esquema e o seed uma vez), 3 backends, 2 balanceadores (nginx e nginx2,
ambos ativos), 2 frontends e a entrada. O caminho é sempre entrada → frontend → nginx → backend →
base de dados: a entrada e os frontends estão na rede `web` com os balanceadores, os balanceadores e
os backends na `app`, os backends e a base de dados na `db`. Só a entrada tem porta publicada: um
endereço único, que passa cada pedido a um frontend que responda. Num só PC a entrada é o único
ponto sem réplica; em produção seria um par com IP partilhado (keepalived).

Cada sessão fica sempre no mesmo caminho: a entrada, os frontends e os balanceadores escolhem pelo
token de sessão (`hash $http_authorization consistent`), e cada backend prefere o seu nó Galera.
O caminho só muda se um dos nós cair, e volta ao original quando ele regressa. O login ainda não
tem token, por isso passa sempre pelo mesmo balanceador: o limite de logins é de 5 por minuto. Cada frontend reparte a API pelos 2 balanceadores e passa ao outro se um falhar, e
o browser repete uma vez uma leitura ou um pedido com identificador que receba 502, 503 ou 504.

A supervisão tem a página **Sistema** (`/sistema`, API `GET /api/admin/system`): mostra por que
entrada, frontend, balanceador, backend e nó Galera passou o pedido e se cada nó responde, atualizada a cada
5 segundos. Parar um contentor (por exemplo `docker compose stop backend3`) põe-no a vermelho.

Com dois nós Galera em queda, o nó que fica não tem quórum: o sistema passa a **modo só de
consulta**. O plano continua visível e o login funciona, mas qualquer gravação é recusada (409
`READ_ONLY`) e o browser mostra um aviso. Quando os nós voltam, o cluster refaz-se sozinho.

Cifra em repouso (opcional): com `DB_ENCRYPTION_KEY` no `.env` (64 caracteres hexadecimais), os 3 nós
cifram as tabelas, o redo log, o binlog e os ficheiros temporários com AES (`db/galera/encryption.cnf`).
Sem a chave, a base de dados corre sem cifra. Perder a chave é perder os dados. Para a ligar num cluster
que já tem dados, reiniciar um nó de cada vez (`docker compose up -d --no-deps galera3`, esperar
`healthy`, depois `galera2` e `galera1`). Ver `04_Documentacao_Tecnica/seguranca.md`.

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
npm run dev:stack  # o mesmo, mas reencaminha /api para o sistema completo em Docker (frontend1)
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
