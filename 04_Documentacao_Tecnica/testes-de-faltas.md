# Testes de faltas T1 a T10

Execução final: 2026-12-20, com o código final (a versão apresentada a 18/12, com a cifra em repouso ativa). Código: `app/backend/tests/cluster/`.
Execução: `PISTAS_CLUSTER=1 python -m pytest tests/cluster -v -s` com o sistema completo a correr.
Saída completa em `06_Dados_Investigacao/medicoes/testes_cluster.txt`; resumo em `testes_faltas.json`.

## Ambiente

| Parte | Configuração |
|---|---|
| Entrada | Um só endereço (`entrada`, `https://localhost:8443`), nginx com TLS 1.2/1.3, à frente de 2 frontends |
| Balanceadores | 2 nginx 1.27 (`nginx`, `nginx2`), ambos ativos; cada sessão segue um caminho (hash do token); limite de 5 logins por minuto em cada um; verificação de saúde passiva |
| Backends | 3 contentores FastAPI. Cada um prefere um nó diferente e passa para os outros se falhar |
| Base de dados | MariaDB 11.4, cluster Galera de 3 nós (`galera1`, `galera2`, `galera3`), cifra em repouso ativa |
| Regra principal | `UNIQUE (stand_id, occupied WITHOUT OVERLAPS)` em `stand_block`, ver `spike-sem-sobreposicao.md` |

Uma "avaria" de um contentor é `docker kill` (SIGKILL, sem aviso a ninguém). O reinício automático do
Docker é desligado durante o teste, para a avaria não ser escondida, e volta a ser ligado no fim.

## Resultados

20/12/2026 · pilha completa em Docker (entrada, 2 frontends, 2 balanceadores, 3 backends, Galera de 3 nós com cifra em repouso) · 12 de 12 testes passaram em 17 min · nenhuma reserva duplicada em nenhum cenário.

| Id | Falta provocada | Esperado | Resultado |
|---|---|---|---|
| T1 | Nó galera2 morto (SIGKILL) durante 60 pedidos de 4 fios | Sem erros visíveis, sem duplicados | 60 de 60 aprovados (201), 60 reservas, nenhuma sobreposição, cluster com 2 nós |
| T2 | Contentor backend1 parado durante 60 pedidos, com reenvio do mesmo identificador | O pedido reenviado funciona, uma reserva por pedido | 60 de 60 aprovados, 60 reservas, 60 identificadores distintos |
| T3 | 20 pedidos simultâneos para o mesmo stand e hora | Exatamente 1 aprovado | 1 aprovado (201) e 19 recusados (409); 1 bloco no stand em cada um dos 3 nós |
| T4 | Mesmo identificador duas vezes, e 12 vezes em simultâneo | 1 reserva por identificador | Mesma reserva devolvida em todas as respostas; 2 reservas no total |
| T5 | galera3 desligado da rede da base de dados | O nó isolado recusa escritas, os outros continuam | galera3 passou a non-Primary e recusou a escrita (erro 1047); 10 de 10 pedidos aprovados pelos outros dois nós |
| T6 | galera2 e galera3 mortos (2 de 3) | Só de consulta: o plano lê-se, nada é gravado | Plano lido (200, X-Read-Only: 1); 5 de 5 gravações recusadas com 409 READ_ONLY; /health em read_only; 0 escritas; o cluster voltou a 3 nós e o pedido seguinte foi aprovado sem X-Read-Only |
| T7 | galera2 morto, 15 reservas feitas, galera2 reiniciado | Sincroniza e volta a juntar-se | galera2 voltou a Synced; 15 reservas iguais nos 3 nós, sem sobreposições |
| T8 | ANA remove uma alocação com galera2 morto | Remoção, aviso e bloco libertado na mesma transação | Estado removed, 1 aviso e 0 blocos em galera1 e galera3, e em galera2 depois de voltar; o despachante vê o aviso |
| T9 | Contentor frontend1 morto | A entrada passa ao outro frontend, mesmo endereço | 15 de 15 páginas em 200, /health em 200, login e reserva (201) no mesmo endereço :8443; frontend1 voltou após reinício |
| T10 | Balanceador nginx morto, depois nginx2 | O outro balanceador assume, mesmo endereço | 20 de 20 reservas aprovadas com cada um parado (no máximo um reenvio com o mesmo identificador), /health em 200; 40 reservas, sem sobreposições |
| Extra | 25 tentativas de login falhadas seguidas | Limite por endereço | 1.º pedido 401, a partir do limite 429 |
| Extra | Paragem limpa (docker stop) de 2 nós | O serviço continua no último nó | Cluster de 1 nó a servir; pedido aprovado (201) |

Histórico: T1 a T8 passaram também a 2026-10-12 (2.ª entrega). A 2026-12-18 entraram a entrada única, o
segundo balanceador e o modo só de consulta: T6 passou a verificar o modo só de consulta (antes esperava
503) e T9 a usar o mesmo endereço. Nesse dia foram também testados à mão: cada frontend morto à vez com 60
pedidos cada (119 de 120 respondidos, o que falhou com 504 no momento da queda é repetido pelo browser) e
um balanceador morto (40 de 40 pedidos respondidos). T10 automatiza o teste do balanceador desde
2026-12-20. Os antigos testes de alertas por e-mail foram retirados com essa funcionalidade.

## O que isto mostra

1. **Escritas duplicadas não aconteceram em nenhum cenário.** A garantia vem da base de dados, não
   do código Python.
2. **Há duas famílias de avaria muito diferentes.** Uma paragem limpa de um nó é um adeus: os outros
   recalculam o quórum e o serviço continua mesmo com um só nó. Uma queda (matar o processo ou
   cortar a rede) pode custar o quórum. Com 2 de 3 nós em queda, o nó que fica não grava nada. É a
   escolha correta para uma regra que não pode falhar, e o preço é ficar só de consulta.
3. **Recusa falsa em corrida entre nós.** Quando dois nós aceitam pedidos sobrepostos ao mesmo
   tempo, o perdedor recebe o erro 1213. O backend repete o pedido (até 6 vezes), por isso o
   despachante só vê uma recusa verdadeira.
4. **Modo só de consulta (desde 18/12).** Quando nenhum nó tem quórum, o backend usa o nó que
   ainda responde só para leituras (`wsrep_dirty_reads`). O plano continua visível e o login
   funciona; qualquer gravação é recusada com 409 `READ_ONLY` e nada é escrito, por isso o nó
   sozinho não se afasta dos outros. As respostas levam o cabeçalho `X-Read-Only: 1` e o browser
   mostra o aviso "Modo só de consulta". A verificação da ligação usa `wsrep_ready`, porque um nó
   sem quórum ainda responde a `SELECT 1`. Durante este modo os logins não ficam no registo de
   auditoria.
5. **Um só endereço (desde 18/12).** A entrada passa cada pedido a um frontend que responda. A
   entrada é o único contentor sem réplica: num PC só um pode ter a porta 8443. Em produção seria um
   par com IP partilhado (keepalived).
6. **Um contentor reiniciado pode mudar de endereço.** Os frontends voltam a ler os nomes dos
   balanceadores a cada 10 s. Se o segundo balanceador cair nesses 10 s depois de o primeiro voltar,
   os dois endereços conhecidos estão mortos e o pedido recebe 504. Foi o que a primeira execução
   de T10 encontrou; o teste espera agora pela releitura antes de derrubar o segundo.

## Limites

- A verificação de saúde do nginx é passiva (open source): um backend que falha duas vezes fica
  de fora 5 segundos. Entre a entrada e os frontends, e entre os frontends e os balanceadores, a
  deteção é por ligação recusada ou tempo esgotado (2 s), e o que falhou fica de fora 5 segundos. Não há verificação ativa. O `proxy_next_upstream` reenvia pedidos falhados
  para outro backend, o que é seguro porque os pedidos têm identificador.
- O reenvio de uma remoção da ANA cuja resposta se perdeu devolve 404 (já estava removida). Não
  duplica nada, mas a ANA vê um erro apesar de a remoção ter sido feita.
- Os 2 balanceadores contam os logins cada um por si (5 por minuto em cada). Os pedidos de login, sem
  token, vão todos ao mesmo balanceador, por isso o limite efetivo é de 5 por minuto. Quando um
  balanceador cai, o primeiro pedido que lhe calha pode receber 504; o browser repete-o uma vez.
- Todos os nós e os contentores correm na mesma máquina. Não foram testadas latência nem perdas
  de pacotes.

## Queda simultânea dos 3 nós

Cada nó recusa criar um cluster novo se não foi o último a sair (`safe_to_bootstrap: 0`), para não
perder reservas confirmadas. Foi confirmado depois de `docker kill` aos 3 nós: o `galera1`
recusou arrancar. É o comportamento correto e exige um procedimento de recuperação:

```powershell
cd app
.\db\galera\recover.ps1
```

O script lê a posição de cada nó (`--wsrep-recover`), escolhe o mais avançado, marca só esse como
seguro e arranca-o primeiro. Testado: os 3 nós tinham a posição 686, o cluster voltou a 3 nós com
os dados intactos e o sistema voltou a responder.

Repetido a 2026-12-20 com a cifra em repouso ativa (o script passa a chave, quando existe, `DB_ENCRYPTION_KEY` ao
`mariadbd --wsrep-recover`, sem a qual os ficheiros cifrados não podem ser lidos): `docker kill` aos 3
nós, os 3 tinham a posição 1450, o cluster voltou a 3 nós a partir do `galera1`, com as 12 reservas e
os 3 reportes iguais nos 3 nós, e o `/health` voltou a 200.
