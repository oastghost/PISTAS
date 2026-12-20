# Testes de faltas T1 a T10

Execução final: 2026-12-20, com o código final. Código: `app/backend/tests/cluster/`.
Execução: `PISTAS_CLUSTER=1 python -m pytest tests/cluster -v -s` com o sistema completo a correr.
Saída completa em `06_Dados_Investigacao/medicoes/testes_cluster.txt`; resumo em `testes_faltas.json`.

## Ambiente

| Parte | Configuração |
|---|---|
| Entradas | 2 frontends (`frontend1` em `:8443`, `frontend2` em `:8444`), nginx com TLS 1.2/1.3 |
| Balanceadores | 2 nginx 1.27 (`nginx`, `nginx2`) com o mesmo nome na rede `web`; limite de 10 logins por minuto por endereço; verificação de saúde passiva |
| Backends | 3 contentores FastAPI. Cada um prefere um nó diferente e passa para os outros se falhar |
| Base de dados | MariaDB 11.4, cluster Galera de 3 nós (`galera1`, `galera2`, `galera3`), cifra em repouso ativa |
| Regra principal | `UNIQUE (stand_id, occupied WITHOUT OVERLAPS)` em `stand_block`, ver `spike-sem-sobreposicao.md` |

Uma "avaria" de um contentor é `docker kill` (SIGKILL, sem aviso a ninguém). O reinício automático do
Docker é desligado durante o teste, para a avaria não ser escondida, e volta a ser ligado no fim.

## Resultados

20/12/2026 · pilha completa em Docker (2 frontends, 2 balanceadores, 3 backends, Galera de 3 nós com cifra em repouso) · 12 de 12 testes passaram em 18 min · nenhuma reserva duplicada em nenhum cenário.

| Id | Falta provocada | Esperado | Resultado |
|---|---|---|---|
| T1 | Nó galera2 morto (SIGKILL) durante 60 pedidos de 4 fios | Sem erros visíveis, sem duplicados | 60 de 60 aprovados (201), 60 reservas, nenhuma sobreposição, cluster com 2 nós |
| T2 | Contentor backend1 parado durante 60 pedidos, com reenvio do mesmo identificador | O pedido reenviado funciona, uma reserva por pedido | 60 de 60 aprovados, 60 reservas, 60 identificadores distintos |
| T3 | 20 pedidos simultâneos para o mesmo stand e hora | Exatamente 1 aprovado | 1 aprovado (201) e 19 recusados (409); 1 bloco no stand em cada um dos 3 nós |
| T4 | Mesmo identificador duas vezes, e 12 vezes em simultâneo | 1 reserva por identificador | Mesma reserva devolvida em todas as respostas; 2 reservas no total |
| T5 | galera3 desligado da rede da base de dados | O nó isolado recusa escritas, os outros continuam | galera3 passou a non-Primary e recusou a escrita (erro 1047); 10 de 10 pedidos aprovados pelos outros dois nós |
| T6 | galera2 e galera3 mortos (2 de 3) | Escritas recusadas, nada escrito | 5 de 5 pedidos recusados com 503, /health em 503, 0 escritas; o cluster voltou a 3 nós e aceitou o pedido seguinte |
| T7 | galera2 morto, 15 reservas feitas, galera2 reiniciado | Sincroniza e volta a juntar-se | galera2 voltou a Synced; 15 reservas iguais nos 3 nós, sem sobreposições |
| T8 | ANA remove uma alocação com galera2 morto | Remoção, aviso e bloco libertado na mesma transação | Estado removed, 1 aviso e 0 blocos em galera1 e galera3, e em galera2 depois de voltar; o despachante vê o aviso |
| T9 | Contentor frontend1 morto | A segunda entrada continua a servir | frontend2 serviu o site, um login e uma reserva (201); frontend1 voltou após reinício |
| T10 | Balanceador nginx morto | O outro balanceador assume | 10 de 10 /health em 200, login e 5 de 5 reservas aprovadas através do nginx2; frontend2 também respondeu; sem sobreposições |
| Extra | 25 tentativas de login falhadas seguidas | Limite por endereço | 1.º pedido 401, a partir do limite 429 |
| Extra | Paragem limpa (docker stop) de 2 nós | O serviço continua no último nó | Cluster de 1 nó a servir; pedido aprovado (201) |

Histórico: T1 a T8 passaram também a 2026-10-12 (2.ª entrega). T9 (frontend) foi acrescentado a
2026-12-18 e T10 (balanceador) a 2026-12-20, quando o segundo balanceador eliminou o último ponto único
de falha. Os antigos testes de alertas por e-mail foram retirados com essa funcionalidade.

## O que isto mostra

1. **Escritas duplicadas não aconteceram em nenhum cenário.** A garantia vem da base de dados, não
   do código Python.
2. **Há duas famílias de avaria muito diferentes.** Uma paragem limpa de um nó é um adeus: os outros
   recalculam o quórum e o serviço continua mesmo com um só nó. Uma queda (matar o processo ou
   cortar a rede) pode custar o quórum. Com 2 de 3 nós em queda, o nó que fica recusa tudo. É a
   escolha correta para uma regra que não pode falhar, e o preço é a indisponibilidade.
3. **Recusa falsa em corrida entre nós.** Quando dois nós aceitam pedidos sobrepostos ao mesmo
   tempo, o perdedor recebe o erro 1213. O backend repete o pedido (até 6 vezes), por isso o
   despachante só vê uma recusa verdadeira.
4. **Não existe modo só de leitura em partição.** Um nó sem quórum recusa também as leituras. É a
   decisão provisória do modelo de faltas e fica assim. Uma alternativa (`wsrep_dirty_reads`)
   daria leituras possivelmente desatualizadas, e não foi implementada.

## Limites

- A verificação de saúde do nginx é passiva (open source): um backend que falha duas vezes fica
  de fora 5 segundos. Entre o frontend e os balanceadores, a deteção é por ligação recusada ou
  tempo esgotado (2 s), e o frontend tenta o outro endereço de `nginx`. Não há verificação ativa. O `proxy_next_upstream` reenvia pedidos falhados
  para outro backend, o que é seguro porque os pedidos têm identificador.
- O reenvio de uma remoção da ANA cuja resposta se perdeu devolve 404 (já estava removida). Não
  duplica nada, mas a ANA vê um erro apesar de a remoção ter sido feita.
- Cada balanceador conta o limite de logins por si: com os dois ativos, o limite efetivo por endereço
  pode chegar a 20 por minuto.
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

Repetido a 2026-12-20 com a cifra em repouso ativa (o script passa a chave `DB_ENCRYPTION_KEY` ao
`mariadbd --wsrep-recover`, sem a qual os ficheiros cifrados não podem ser lidos): `docker kill` aos 3
nós, os 3 tinham a posição 1450, o cluster voltou a 3 nós a partir do `galera1`, com as 12 reservas e
os 3 reportes iguais nos 3 nós, e o `/health` voltou a 200.
