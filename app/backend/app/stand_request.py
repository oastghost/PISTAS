"""Verificação de pedidos de stand com um solver de CSP (Constraint Satisfaction Problem)
escrito de raiz: procura em profundidade com retrocesso (backtracking), forward checking
e as heurísticas MRV (Minimum Remaining Values) e LCV (Least Constraining Value).

É o módulo do protótipo do Milestone 2 (protoIA/stand_request.py) ligado à aplicação. O motor
não mudou. O que mudou foi a origem dos dados: em vez de ler o database.json no arranque, as
funções recebem `db`, que o backend constrói a partir da base de dados (ver reservations.py).

`db` tem as mesmas partes do database.json:
  turnaround_minutes  minutos que o stand fica ocupado depois da saída
  aircraft            {tipo: envergadura em metros}
  stands              {id: {"apron": ..., "max_wingspan_m": ...}}
  reservations        [{"stand", "start", "end"}], datas ISO, sem o turnaround
  ana_removals        [{"registration", "stand"}]
O pedido (`request`) tem registration, aircraft, stand, start e end.

O módulo só lê. Nunca escreve: quem tem a última palavra é a base de dados.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta


def parse_time(text):
    return datetime.fromisoformat(text)


def violated_rules(stand_id, request, db):
    """Regras que o stand viola neste pedido. Lista vazia = o stand está correto."""
    if stand_id not in db["stands"]:
        return ["UNKNOWN_STAND"]
    turnaround = timedelta(minutes=db["turnaround_minutes"])
    start = parse_time(request["start"])
    end = parse_time(request["end"]) + turnaround
    violated = []
    if db["stands"][stand_id]["max_wingspan_m"] < db["aircraft"][request["aircraft"]]:
        violated.append("TOO_SMALL")
    for r in db["reservations"]:
        if (
            r["stand"] == stand_id
            and parse_time(r["start"]) < end
            and start < parse_time(r["end"]) + turnaround
        ):
            violated.append("OCCUPIED")
            break
    if {"registration": request["registration"], "stand": stand_id} in db["ana_removals"]:
        violated.append("REMOVED_BY_ANA")
    return violated


# --- Motor de CSP genérico: só conhece variáveis, domínios e restrições ---


@dataclass
class Constraint:
    """Restrição sobre um conjunto de variáveis (`scope`). `satisfied(assignment)`
    deve devolver True quando a atribuição (parcial ou total) não a viola."""

    scope: tuple
    satisfied: Callable[[dict], bool]


@dataclass
class CSP:
    variables: list
    domains: dict  # var -> lista de stands
    constraints: list  # list[Constraint]

    def constraints_on(self, var):
        return [c for c in self.constraints if var in c.scope]


def is_consistent(csp, var, value, assignment):
    """A atribuição var=value não viola nenhuma restrição já totalmente instanciada."""
    trial = {**assignment, var: value}
    return all(
        c.satisfied(trial) for c in csp.constraints_on(var) if all(v in trial for v in c.scope)
    )


def forward_check(csp, var, value, domains, assignment):
    """Depois de atribuir var=value, remove dos domínios das variáveis vizinhas ainda
    por atribuir os valores que ficariam inconsistentes. Devolve os novos domínios, ou
    None se algum domínio ficar vazio (a atribuição não pode ser completada: poda)."""
    pruned = {v: list(d) for v, d in domains.items()}
    trial = {**assignment, var: value}
    for c in csp.constraints_on(var):
        for other in c.scope:
            if other == var or other in assignment:
                continue
            pruned[other] = [val for val in pruned[other] if c.satisfied({**trial, other: val})]
            if not pruned[other]:
                return None
    return pruned


def select_unassigned_variable(csp, assignment, domains):
    """Heurística MRV (Minimum Remaining Values): escolhe a variável por atribuir com
    menos valores ainda possíveis no seu domínio: falha mais cedo, procura menos."""
    unassigned = [v for v in csp.variables if v not in assignment]
    return min(unassigned, key=lambda v: len(domains[v]))


def backtracking_search(csp, limit=1):
    """Procura em profundidade com retrocesso e forward checking.

    Os domínios já vêm ordenados por preferência, por isso percorrê-los pela ordem dada
    funciona como heurística LCV (Least Constraining Value): os valores mais desejáveis
    são tentados primeiro. Devolve até `limit` soluções completas (dict var -> valor).
    """
    solutions = []

    def backtrack(assignment, domains):
        if len(solutions) >= limit:
            return
        if len(assignment) == len(csp.variables):
            solutions.append(dict(assignment))
            return
        var = select_unassigned_variable(csp, assignment, domains)
        for value in domains[var]:
            if len(solutions) >= limit:
                return
            if not is_consistent(csp, var, value, assignment):
                continue
            assignment[var] = value
            pruned = forward_check(csp, var, value, domains, assignment)
            if pruned is not None:
                backtrack(assignment, pruned)
            del assignment[var]

    backtrack({}, csp.domains)
    return solutions


# --- Modelo dos stands ---


def valid_stand(stand_id, request, db):
    return not violated_rules(stand_id, request, db)


def build_csp(request, candidate_stands, db):
    """Uma única variável "stand", cujo domínio são os stands candidatos (já ordenados
    por preferência); a restrição unária é a validade do stand para este pedido."""
    constraint = Constraint(scope=("stand",), satisfied=lambda a: valid_stand(a["stand"], request, db))
    return CSP(variables=["stand"], domains={"stand": candidate_stands}, constraints=[constraint])


def verify(request, db):
    """Devolve (approved, violated). Aprovado se o CSP com domínio = {stand pedido} tiver
    solução, ou seja, se esse stand satisfizer a restrição de validade."""
    violated = violated_rules(request["stand"], request, db)
    csp = build_csp(request, [request["stand"]], db)
    approved = len(backtracking_search(csp, limit=1)) == 1
    return approved, violated


def alternatives(request, db, limit=5):
    """Até `limit` stands válidos, do melhor para o pior: mesmo apron, depois menos envergadura
    por usar, por fim o id como desempate. O domínio do CSP já vem ordenado por esta preferência,
    por isso a procura devolve directamente as `limit` melhores soluções (heurística LCV)."""
    stands = db["stands"]
    wanted_apron = stands.get(request["stand"], {}).get("apron")
    wingspan = db["aircraft"][request["aircraft"]]

    def preference(sid):
        other_apron = stands[sid]["apron"] != wanted_apron
        spare_cm = round((stands[sid]["max_wingspan_m"] - wingspan) * 100)
        return other_apron, spare_cm, sid

    ordered = sorted((sid for sid in stands if sid != request["stand"]), key=preference)
    csp = build_csp(request, ordered, db)
    solutions = backtracking_search(csp, limit=limit)
    return [solution["stand"] for solution in solutions]
