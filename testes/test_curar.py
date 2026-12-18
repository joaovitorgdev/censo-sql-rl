import pytest

from censo_sql.benchmark import TABELAS
from censo_sql.curar import concordar, fatia
from censo_sql.executor import Executor


@pytest.fixture(scope="module")
def executor():
    with Executor("testes/dados/amostra_rr_ap.duckdb", TABELAS, timeout_s=10) as ex:
        yield ex


def test_fatia_e_fixa_e_respeita_as_proporcoes():
    ids = [f"lote-{n:04d}" for n in range(3000)]
    assert [fatia(i) for i in ids] == [fatia(i) for i in ids]
    teste = sum(fatia(i) == "teste" for i in ids) / len(ids)
    sft = sum(fatia(i) == "sft" for i in ids) / len(ids)
    assert 0.27 < teste < 0.33 and 0.47 < sft < 0.53


def test_concordar_fica_so_com_resultado_igual(executor):
    perguntas = [
        {"id": "a", "sql": "SELECT count(*) FROM escola"},
        {"id": "b", "sql": "SELECT count(*) FROM escola WHERE sg_uf = 'RR'"},
        {"id": "c", "sql": "SELECT 1"},
    ]
    anotacao = [
        {"id": "a", "sql": "SELECT COUNT(co_entidade) FROM escola"},
        {"id": "b", "sql": "SELECT count(*) FROM escola"},
    ]
    assert [p["id"] for p in concordar(perguntas, anotacao, executor)] == ["a"]
