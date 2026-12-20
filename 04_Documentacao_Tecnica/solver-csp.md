# Módulo de IA da A PISTAS: verificação de pedidos de stand (CSP)

Código: `app/backend/app/stand_request.py` (motor e modelo) e `app/backend/app/reservations.py` (ligação à
base de dados e à API). Escrito de raiz, só com a biblioteca standard do Python.

É o módulo do protótipo do Milestone 2 de Inteligência Artificial, ligado à aplicação. Substitui os antigos
`csp.py` e `solver.py`.

## O que faz

Em cada `POST /api/reservations` o backend valida o formulário, lê os stands, os blocos ocupados que se
cruzam com o voo e os stands que a ANA retirou a essa matrícula, e chama o módulo:

- `verify(request, db)` devolve `(aprovado, regras)`. Regras: `UNKNOWN_STAND`, `TOO_SMALL`, `OCCUPIED`,
  `REMOVED_BY_ANA`.
- `alternatives(request, db)` devolve até 5 stands válidos, do melhor para o pior: mesmo apron, depois menos
  envergadura por usar, depois o identificador. Nunca o stand pedido.

Se o pedido for recusado, a resposta 409 traz `violated` e `alternatives`. O módulo só lê. Quem decide em
definitivo é a base de dados (`WITHOUT OVERLAPS`): se outro pedido gravar primeiro, a recusa tem o mesmo
formato.

## Motor

| Elemento | Papel |
|---|---|
| `Constraint`, `CSP` | variáveis, domínios e restrições |
| `backtracking_search` | procura em profundidade com retrocesso, até `limit` soluções |
| `forward_check` | retira dos vizinhos os valores que a escolha deixa de permitir |
| `select_unassigned_variable` | MRV: a variável com menos valores no domínio |
| ordem do domínio | os valores preferidos são tentados primeiro |

## Limitações a saber

- Na aplicação há uma só variável (um voo) e uma restrição unária. O MRV não tem nada para escolher e o
  forward checking não tem vizinhos para podar. Os testes com N-rainhas mostram o motor a funcionar com várias
  variáveis.
- A ordem do domínio é uma preferência fixa, não a heurística LCV calculada a partir do efeito noutras
  variáveis.
- O motor encontra soluções, não otimiza um custo total.
- "Mesmo apron primeiro" pode propor um stand grande a um avião pequeno quando o apron pedido só tem stands
  grandes.

## Como foi testado

- `tests/test_stand_request.py`: os seis pedidos do Milestone 2 dão o mesmo resultado; em 300 cenários
  aleatórios nos 84 stands reais as propostas são iguais às de um oráculo simples (`tests/first_fit_oracle.py`);
  determinismo; N-rainhas.
- `tests/test_reservations.py`: a integração por HTTP com uma base de dados real.
- `scripts/measure_ai.py`: tempos e qualidade em cenários dinâmicos, resultados em
  `06_Dados_Investigacao/medicoes/`.

O módulo aparece nos diagramas `diagramas/02-componentes.png` (componente `stand_request.py`) e
`diagramas/03-sequencia-reserva.png` (chamadas `verify` e `alternatives` em cada pedido).
