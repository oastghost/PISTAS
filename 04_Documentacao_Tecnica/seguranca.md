# Segurança da A PISTAS

Estado final (3.ª entrega). Cada mecanismo indica onde está no código e como foi verificado.

## Autenticação e sessões

| Mecanismo | Onde | Verificação |
|---|---|---|
| Palavras-passe só com Argon2id e sal aleatório, mínimo de 12 caracteres | `app/backend/app/security.py` | `tests/test_accounts.py` |
| Mudança obrigatória da palavra-passe no primeiro acesso | `must_change_password`, `routes.py` | `tests/test_first_login.py` |
| O login faz o mesmo trabalho quando a conta não existe (não revela contas) | `routes.py`, `security.verify_password` | revisão de código |
| Token JWT assinado (`JWT_SECRET`), 30 minutos | `security.create_token` | `tests/test_accounts.py` |
| Estado da conta lido da base de dados em cada pedido: conta desativada perde o acesso já | `security.current_user` | `tests/test_accounts.py` |
| Limite de logins e mudanças de palavra-passe por endereço: 5 por minuto em cada balanceador (429). Os logins, ainda sem token, vão todos ao mesmo balanceador, por isso o limite efetivo é de 5 por minuto | `app/nginx/nginx.conf` | teste de cluster `test_login_is_rate_limited_by_nginx` |

## Autorização

Cada rota exige um papel (`require_role`), verificado no backend e não só no ecrã. Um despachante só pede
voos com os prefixos da sua companhia e só vê os avisos da sua companhia; uma empresa de assistência só vê os
pedidos dirigidos a ela; só a ANA remove alocações e decide reportes; só o supervisor gere contas,
companhias (criar e remover), prefixos e empresas de assistência, e vê a página Sistema (`GET /api/admin/system`, `tests/test_system.py`). Testado em `tests/test_reservations.py`,
`tests/test_prefixes.py` e `tests/test_accounts.py`.

## Dados em trânsito

- HTTPS com TLS 1.2 e 1.3 na entrada (`app/entrada/nginx.conf`) e nos frontends (`app/frontend/nginx.conf`), HSTS, `X-Content-Type-Options:
  nosniff`, `X-Frame-Options: DENY`, `server_tokens off`.
- O certificado é autoassinado, gerado no arranque do contentor (`app/frontend/10-selfsigned.sh`). Em
  produção seria substituído por um certificado de uma autoridade reconhecida.
- Só a entrada tem porta publicada (8443), e só em `127.0.0.1`. Frontends, balanceadores, backends e base de dados estão
  em redes Docker internas (`web`, `app`, `db`), cada camada só vê a seguinte. A entrada substitui o `X-Forwarded-For` que o cliente envie, por isso o limite de logins conta o endereço real.
- O caminho `/probe/` dos balanceadores (usado pela página Sistema) só aceita os nomes `frontendN` e `entrada`, e os frontends não o reencaminham: não é acessível de fora.
- Limite conhecido: o tráfego interno (entrada → frontend → nginx → backend → base de dados) e a replicação Galera não
  são cifrados.

## Dados em repouso

Opcional: quando `DB_ENCRYPTION_KEY` está definida no `.env`, os três nós Galera cifram com AES
(`file_key_management`, `AES_CTR`), configurado em `app/db/galera/encryption.cnf`. Sem a chave, a base de
dados corre sem cifra, como antes. Nesta instalação está ativa:

| Dados | Opção |
|---|---|
| Tabelas InnoDB (todas; criar uma tabela sem cifra é recusado) | `innodb_encrypt_tables = FORCE` |
| Redo log | `innodb_encrypt_log = ON` |
| Tabelas temporárias e ficheiros temporários | `innodb_encrypt_temporary_tables`, `encrypt_tmp_files` |
| Binlog | `encrypt_binlog = ON` |

A chave (64 caracteres hexadecimais) está em `DB_ENCRYPTION_KEY` no `.env`, fora do repositório. O
`app/db/galera/start.sh` escreve-a no arranque em `/run/pistas/keyfile`, dentro do contentor, com permissões
só para o utilizador `mysql`, e copia `encryption.cnf` para a configuração do MariaDB. Os três nós partilham a chave porque a transferência de estado (SST por rsync)
copia os ficheiros cifrados tal como estão. O `recover.ps1` lê a mesma chave para recuperar o cluster.

Verificação de 20/12/2026, nos três nós:

```
nó       cluster  contas  tabelas cifradas  innodb_encrypt_log  encrypt_binlog
galera1  3        16      14 de 14          1                   1
galera2  3        16      14 de 14          1                   1
galera3  3        16      14 de 14          1                   1
```

e `grep` do nome de utilizador `tap` no ficheiro `pistas/app_user.ibd` devolve 0 ocorrências.

A cifra foi ativada sobre dados existentes, reiniciando um nó de cada vez: as threads de cifra do InnoDB
cifram as tabelas em segundo plano, sem parar o serviço.

Limites: a cache de replicação do Galera (`galera.cache`) não é cifrada; a chave está num ficheiro `.env`,
sem gestor de chaves nem rotação; perder a chave é perder os dados.

## Auditoria

A tabela `audit_log` regista: `login`, `login_failed`, `password_changed`, `ana_removal`, `report_removed`, `report_kept`,
`airline_created`, `airline_removed`, `prefix_added`, `prefix_removed`, `handling_company_created`, `handling_company_removed`, `user_created`,
`user_enabled`, `user_disabled` e `password_reset`. Nunca guarda palavras-passe.

- Durante o modo só de consulta (sem maioria) nada pode ser gravado, por isso os logins desse período não ficam no registo.
- É independente de qualquer componente individual: está no cluster, replicada de forma síncrona nos três
  nós, e sobrevive à queda de qualquer frontend, balanceador, backend ou de um nó.
- A ação e o seu registo são gravados na mesma transação (`reservations.py`, `admin.py`): não há ação sem
  registo nem registo sem ação.
- O supervisor consulta os últimos 200 registos na aplicação (`GET /api/admin/audit`).
- Os contentores escrevem também os seus registos de acesso para o Docker (`docker compose logs`).

## Segredos

`DB_PASSWORD`, `DB_ROOT_PASSWORD`, `JWT_SECRET`, `SEED_PASSWORD` e `DB_ENCRYPTION_KEY` ficam no `.env`, que
o `.gitignore` exclui. O repositório só tem `app/.env.example`, sem valores.
