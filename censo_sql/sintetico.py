"""Dados sintéticos de treino: famílias de templates com paráfrases, conferidos no banco.

O teste é escrito à mão por três autores (benchmark/); o treino sai daqui. Para não vazar, descarta todo par cujo
SQL normalizado ou pergunta normalizada coincida com um item do teste.

Uso: uv run python -m censo_sql.sintetico --n 6000 --saida dados/treino.jsonl
"""

import argparse
import json
import random
import re
import unicodedata
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import sqlglot

from .benchmark import TABELAS, carregar_jsonl, problemas_do_ouro
from .executor import Executor

UFS = {
    "AC": "do Acre",
    "AL": "de Alagoas",
    "AP": "do Amapá",
    "AM": "do Amazonas",
    "BA": "da Bahia",
    "CE": "do Ceará",
    "DF": "do Distrito Federal",
    "ES": "do Espírito Santo",
    "GO": "de Goiás",
    "MA": "do Maranhão",
    "MT": "de Mato Grosso",
    "MS": "de Mato Grosso do Sul",
    "MG": "de Minas Gerais",
    "PA": "do Pará",
    "PB": "da Paraíba",
    "PR": "do Paraná",
    "PE": "de Pernambuco",
    "PI": "do Piauí",
    "RJ": "do Rio de Janeiro",
    "RN": "do Rio Grande do Norte",
    "RS": "do Rio Grande do Sul",
    "RO": "de Rondônia",
    "RR": "de Roraima",
    "SC": "de Santa Catarina",
    "SP": "de São Paulo",
    "SE": "de Sergipe",
    "TO": "do Tocantins",
}
REGIOES = {
    "Norte": "da região Norte",
    "Nordeste": "do Nordeste",
    "Sudeste": "do Sudeste",
    "Sul": "da região Sul",
    "Centro-Oeste": "do Centro-Oeste",
}
DEPENDENCIAS = {1: "federais", 2: "estaduais", 3: "municipais", 4: "privadas"}
LOCALIZACOES = {1: "urbanas", 2: "rurais"}
INFRA = {
    "in_biblioteca": "biblioteca",
    "in_internet": "internet",
    "in_laboratorio_informatica": "laboratório de informática",
    "in_laboratorio_ciencias": "laboratório de ciências",
    "in_quadra_esportes": "quadra de esportes",
    "in_agua_potavel": "água potável",
    "in_esgoto_rede_publica": "esgoto da rede pública",
    "in_energia_rede_publica": "energia da rede pública",
    "in_banheiro_pne": "banheiro acessível",
    "in_refeitorio": "refeitório",
    "in_sala_leitura": "sala de leitura",
    "in_parque_infantil": "parque infantil",
    "in_acessibilidade_rampas": "rampas de acessibilidade",
    "in_banda_larga": "banda larga",
    "in_sala_atendimento_especial": "sala de atendimento educacional especializado",
    "in_orgao_gremio_estudantil": "grêmio estudantil",
    "in_cozinha": "cozinha",
    "in_sala_professor": "sala de professores",
}
ETAPAS = {
    "qt_mat_bas": "na educação básica",
    "qt_mat_inf_cre": "em creche",
    "qt_mat_inf_pre": "na pré-escola",
    "qt_mat_fund_ai": "nos anos iniciais do ensino fundamental",
    "qt_mat_fund_af": "nos anos finais do ensino fundamental",
    "qt_mat_fund": "no ensino fundamental",
    "qt_mat_med": "no ensino médio",
    "qt_mat_eja": "na EJA",
    "qt_mat_prof": "na educação profissional",
    "qt_mat_esp": "na educação especial",
    "qt_mat_bas_int": "em tempo integral",
    "qt_mat_bas_n": "no período noturno",
    "qt_mat_bas_ead": "a distância",
}
RAZOES = {  # (numerador, denominador, tabela do denominador, texto)
    "turma": ("qt_mat_bas", "qt_tur_bas", "turma", "alunos por turma"),
    "docente": ("qt_mat_bas", "qt_doc_bas", "docente", "alunos por docente"),
}  # fmt: skip
ATIVA = "e.tp_situacao_funcionamento = 1"


def _recorte(rng: random.Random, *, uf: bool | None = None) -> tuple[list[str], str, str]:
    """Filtros de escola (SQL) + adjetivos e lugar em português."""
    filtros, adjetivos, lugar = [ATIVA], [], ""
    if rng.random() < 0.5:
        d = rng.choice(list(DEPENDENCIAS))
        filtros.append(f"e.tp_dependencia = {d}")
        adjetivos.append(DEPENDENCIAS[d])
    if rng.random() < 0.4:
        loc = rng.choice(list(LOCALIZACOES))
        filtros.append(f"e.tp_localizacao = {loc}")
        adjetivos.append(LOCALIZACOES[loc])
    usar_uf = rng.random() < 0.75 if uf is None else uf
    if usar_uf:
        sigla = rng.choice(list(UFS))
        filtros.append(f"e.sg_uf = '{sigla}'")
        lugar = UFS[sigla]
    elif uf is None and rng.random() < 0.5:
        regiao = rng.choice(list(REGIOES))
        filtros.append(f"e.no_regiao = '{regiao}'")
        lugar = REGIOES[regiao]
    return filtros, " ".join(adjetivos), lugar


def _escolas(adjetivos: str, lugar: str, rng: random.Random) -> str:
    ativas = rng.choice(["", " em atividade", " em funcionamento"])
    return " ".join(p for p in ["escolas", adjetivos] if p) + ativas + (f" {lugar}" if lugar else "")


def _where(filtros: list[str]) -> str:
    return " AND ".join(filtros)


def f_contagem(rng):
    filtros, adj, lugar = _recorte(rng)
    p = rng.choice(["Quantas {e} existem?", "Qual é o número de {e}?", "Quantas são as {e}?"])
    return "contagem", p.format(e=_escolas(adj, lugar, rng)), f"SELECT count(*) FROM escola e WHERE {_where(filtros)}"


def f_infra(rng):
    filtros, adj, lugar = _recorte(rng)
    a, b = rng.sample(list(INFRA), 2)
    modo = rng.choice(["e", "ou", "sem"])
    cond = {"e": f"e.{a} = 1 AND e.{b} = 1", "ou": f"(e.{a} = 1 OR e.{b} = 1)", "sem": f"e.{a} = 1 AND e.{b} = 0"}[modo]
    texto = {"e": f"têm {INFRA[a]} e {INFRA[b]}", "ou": f"têm {INFRA[a]} ou {INFRA[b]}",
             "sem": f"têm {INFRA[a]} mas não têm {INFRA[b]}"}[modo]  # fmt: skip
    p = f"Quantas {_escolas(adj, lugar, rng)} {texto}?"
    return "infraestrutura", p, f"SELECT count(*) FROM escola e WHERE {_where(filtros)} AND {cond}"


def f_percentual(rng):
    filtros, adj, lugar = _recorte(rng)
    a = rng.choice(list(INFRA))
    p = rng.choice(["Qual o percentual de {e} que têm {i}?", "Que porcentagem das {e} tem {i}?",
                    "Em que proporção, em %, as {e} contam com {i}?"])  # fmt: skip
    sql = f"SELECT 100.0 * avg(e.{a}) FROM escola e WHERE {_where(filtros)}"
    return "percentual", p.format(e=_escolas(adj, lugar, rng), i=INFRA[a]), sql


def f_matriculas(rng):
    filtros, adj, lugar = _recorte(rng)
    col = rng.choice(list(ETAPAS))
    p = rng.choice(["Quantas matrículas {et} há nas {e}?", "Qual o total de matrículas {et} nas {e}?"])
    sql = f"SELECT sum(m.{col}) FROM escola e JOIN matricula m USING (co_entidade) WHERE {_where(filtros)}"
    return "etapas", p.format(et=ETAPAS[col], e=_escolas(adj, lugar, rng)), sql


def f_agrupamento(rng):
    filtros, adj, lugar = _recorte(rng, uf=False)
    grupo, nome = rng.choice([("e.no_regiao", "região"), ("e.tp_dependencia", "dependência administrativa"),
                              ("e.tp_localizacao", "localização")])  # fmt: skip
    if rng.random() < 0.5:
        p = f"Quantas {_escolas(adj, lugar, rng)} há em cada {nome}?"
        sql = f"SELECT {grupo}, count(*) FROM escola e WHERE {_where(filtros)} GROUP BY {grupo}"
    else:
        col = rng.choice(list(ETAPAS))
        p = f"Qual o total de matrículas {ETAPAS[col]} por {nome}, considerando as {_escolas(adj, lugar, rng)}?"
        sql = (f"SELECT {grupo}, sum(m.{col}) FROM escola e JOIN matricula m USING (co_entidade) "
               f"WHERE {_where(filtros)} GROUP BY {grupo}")  # fmt: skip
    return "agrupamento", p, sql


def f_ranking_municipios(rng):
    filtros, adj, lugar = _recorte(rng, uf=True)
    col, n = rng.choice(list(ETAPAS)), rng.choice([3, 5, 10])
    p = f"Quais os {n} municípios com mais matrículas {ETAPAS[col]} nas {_escolas(adj, lugar, rng)}?"
    sql = (f"SELECT e.no_municipio, sum(m.{col}) AS total FROM escola e JOIN matricula m USING (co_entidade) "
           f"WHERE {_where(filtros)} GROUP BY e.co_municipio, e.no_municipio "
           f"ORDER BY total DESC LIMIT {n}")  # fmt: skip
    return "ranking", p, sql


def f_ranking_ufs(rng):
    filtros, adj, _ = _recorte(rng, uf=False)
    a, n = rng.choice(list(INFRA)), rng.choice([3, 5])
    sentido, palavra = rng.choice([("DESC", "maiores"), ("ASC", "menores")])
    p = f"Quais as {n} UFs com os {palavra} percentuais de {_escolas(adj, '', rng)} com {INFRA[a]}?"
    sql = (f"SELECT e.sg_uf, 100.0 * avg(e.{a}) AS pct FROM escola e WHERE {_where(filtros)} "
           f"GROUP BY e.sg_uf ORDER BY pct {sentido} LIMIT {n}")  # fmt: skip
    return "ranking", p, sql


def f_razao(rng):
    filtros, adj, lugar = _recorte(rng)
    num, den, tabela, texto = RAZOES[rng.choice(list(RAZOES))]
    p = rng.choice(["Quantos {t} há, em média, nas {e}?", "Qual a razão de {t} nas {e}?"])
    sql = (f"SELECT sum(m.{num}) * 1.0 / sum(x.{den}) FROM escola e JOIN matricula m USING (co_entidade) "
           f"JOIN {tabela} x USING (co_entidade) WHERE {_where(filtros)}")  # fmt: skip
    return "razao", p.format(t=texto, e=_escolas(adj, lugar, rng)), sql


def f_populacao(rng):
    sigla, col = rng.choice(list(UFS)), rng.choice(["qt_mat_bas", "qt_mat_inf_cre", "qt_mat_med"])
    n = rng.choice([3, 5])
    p = (f"Quais os {n} municípios {UFS[sigla]} com mais matrículas {ETAPAS[col]} por mil habitantes, "
         f"somando todas as escolas em atividade?")  # fmt: skip
    sql = (
        f"SELECT mu.no_municipio, 1000.0 * sum(m.{col}) / mu.populacao AS taxa FROM escola e "
        "JOIN matricula m USING (co_entidade) JOIN municipio mu USING (co_municipio) "
        f"WHERE {ATIVA} AND e.sg_uf = '{sigla}' GROUP BY mu.co_municipio, mu.no_municipio, mu.populacao "
        f"ORDER BY taxa DESC LIMIT {n}"
    )
    return "populacao", p, sql


def f_comparacao(rng):
    filtros, adj, lugar = _recorte(rng, uf=True)
    filtros = [f for f in filtros if "tp_localizacao" not in f]
    adj = " ".join(w for w in adj.split() if w not in LOCALIZACOES.values())
    a = rng.choice(list(INFRA))
    p = (f"Qual a diferença, em pontos percentuais, entre o percentual de escolas urbanas e o de rurais com "
         f"{INFRA[a]}, entre as {_escolas(adj, lugar, rng)}?")  # fmt: skip
    sql = (f"SELECT 100.0 * avg(e.{a}) FILTER (WHERE e.tp_localizacao = 1) - "
           f"100.0 * avg(e.{a}) FILTER (WHERE e.tp_localizacao = 2) FROM escola e WHERE {_where(filtros)}")  # fmt: skip
    return "comparacao", p, sql


def f_subconsulta(rng):
    sigla, a = rng.choice(list(UFS)), rng.choice(list(INFRA))
    if rng.random() < 0.5:
        p = f"Em quantos municípios {UFS[sigla]} nenhuma escola em atividade tem {INFRA[a]}?"
        sql = (f"SELECT count(*) FROM (SELECT e.co_municipio FROM escola e WHERE {ATIVA} AND e.sg_uf = '{sigla}' "
               f"GROUP BY e.co_municipio HAVING max(e.{a}) = 0)")  # fmt: skip
    else:
        p = f"Quantas escolas {UFS[sigla]} têm mais matrículas na educação básica do que a média das escolas da UF?"
        sql = (f"SELECT count(*) FROM escola e JOIN matricula m USING (co_entidade) WHERE {ATIVA} AND "
               f"e.sg_uf = '{sigla}' AND m.qt_mat_bas > (SELECT avg(m2.qt_mat_bas) FROM escola e2 JOIN matricula m2 "
               f"USING (co_entidade) WHERE e2.tp_situacao_funcionamento = 1 AND e2.sg_uf = '{sigla}')")  # fmt: skip
    return "subconsulta", p, sql


FAMILIAS: dict[str, Callable] = {f.__name__[2:]: f for f in (
    f_contagem, f_infra, f_percentual, f_matriculas, f_agrupamento, f_ranking_municipios, f_ranking_ufs,
    f_razao, f_populacao, f_comparacao, f_subconsulta,
)}  # fmt: skip


def normalizar_sql(sql: str) -> str:
    try:
        return sqlglot.transpile(sql, read="duckdb", write="duckdb", pretty=False)[0].lower()
    except sqlglot.errors.ParseError:
        return " ".join(sql.lower().split())


def normalizar_pergunta(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\W+", " ", sem_acento.lower()).strip()


def _empata_no_limite(sql: str, executor: Executor) -> bool:
    m = re.search(r"LIMIT (\d+)$", sql)
    if not m:
        return False
    n = int(m.group(1))
    r = executor.executar(sql[: m.start()] + f"LIMIT {n + 1}")
    return r.ok and len(r.linhas) > n and r.linhas[n - 1][-1] == r.linhas[n][-1]


def gerar(n: int, executor: Executor, teste: list[dict], semente: int = 0) -> list[dict]:
    rng = random.Random(semente)
    proibidos_sql = {normalizar_sql(i["sql"]) for i in teste}
    proibidas_perguntas = {normalizar_pergunta(i["pergunta"]) for i in teste}
    vistos, saida, tentativas = set(), [], 0
    nomes = list(FAMILIAS)
    while len(saida) < n and tentativas < n * 20:
        tentativas += 1
        familia = nomes[tentativas % len(nomes)]
        categoria, pergunta, sql = FAMILIAS[familia](rng)
        chave_sql, chave_p = normalizar_sql(sql), normalizar_pergunta(pergunta)
        if chave_p in vistos or chave_sql in proibidos_sql or chave_p in proibidas_perguntas:
            continue
        vistos.add(chave_p)
        if problemas_do_ouro(sql, executor) or _empata_no_limite(sql, executor):
            continue
        saida.append({"id": f"S-{len(saida) + 1:05d}", "familia": familia, "categoria": categoria,
                      "pergunta": pergunta, "sql": sql})  # fmt: skip
    return saida


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--n", type=int, default=6000)
    args.add_argument("--banco", default="dados/censo.duckdb")
    args.add_argument("--teste", type=Path, default=Path("benchmark/teste.jsonl"))
    args.add_argument("--saida", type=Path, default=Path("dados/treino.jsonl"))
    args.add_argument("--semente", type=int, default=0)
    a = args.parse_args()
    teste = carregar_jsonl(a.teste) if a.teste.exists() else []
    with Executor(a.banco, TABELAS, timeout_s=30) as ex:
        itens = gerar(a.n, ex, teste, a.semente)
    a.saida.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in itens), encoding="utf-8")
    print(f"{len(itens)} pares em {a.saida}; por família: {dict(Counter(i['familia'] for i in itens))}")


if __name__ == "__main__":
    main()
