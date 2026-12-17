import random

import pytest

from censo_sql.benchmark import TABELAS
from censo_sql.executor import Executor
from censo_sql.politica import validar
from censo_sql.sintetico import FAMILIAS, gerar, normalizar_pergunta, normalizar_sql


@pytest.fixture(scope="module")
def executor():
    with Executor("testes/dados/amostra_rr_ap.duckdb", TABELAS, timeout_s=10) as ex:
        yield ex


def test_toda_familia_gera_sql_que_passa_na_politica():
    rng = random.Random(1)
    for nome, familia in FAMILIAS.items():
        for _ in range(30):
            categoria, pergunta, sql = familia(rng)
            assert pergunta.endswith("?") and categoria, nome
            validar(sql, TABELAS)


def test_gerar_confere_no_banco_e_nao_vaza_o_teste(executor):
    pares = gerar(40, executor, teste=[], semente=3)
    assert len(pares) > 10
    assert len({normalizar_pergunta(p["pergunta"]) for p in pares}) == len(pares)
    teste = [{"pergunta": pares[0]["pergunta"].upper(), "sql": "SELECT 1"}, {"pergunta": "x?", "sql": pares[1]["sql"]}]
    de_novo = gerar(40, executor, teste=teste, semente=3)
    assert pares[0]["pergunta"] not in {p["pergunta"] for p in de_novo}
    assert normalizar_sql(pares[1]["sql"]) not in {normalizar_sql(p["sql"]) for p in de_novo}


def test_normalizacoes():
    assert normalizar_pergunta("Quantas   escolas há no Piauí?") == "quantas escolas ha no piaui"
    assert normalizar_sql("select  count(*)  FROM escola") == normalizar_sql("SELECT COUNT(*) FROM escola")
