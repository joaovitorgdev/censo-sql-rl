import duckdb
import pytest

from censo_sql.executor import Executor, conectar
from censo_sql.recompensa import extrair_sql, recompensa


@pytest.fixture(scope="module")
def banco(tmp_path_factory):
    caminho = tmp_path_factory.mktemp("db") / "mini.duckdb"
    con = duckdb.connect(str(caminho))
    con.execute(
        "CREATE TABLE escola (co_entidade INTEGER, co_municipio INTEGER, tp_dependencia INTEGER, qt_mat_bas INTEGER)"
    )
    con.execute("INSERT INTO escola VALUES (1, 10, 2, 100), (2, 10, 3, 50), (3, 20, 2, NULL), (4, 20, 4, 30)")
    con.close()
    return caminho


@pytest.fixture(scope="module")
def executor(banco):
    with Executor(banco, tabelas={"escola"}, timeout_s=3) as ex:
        yield ex


def test_executa_consulta_valida(executor):
    r = executor.executar("SELECT COUNT(*) FROM escola WHERE tp_dependencia = 2")
    assert r.ok and r.linhas == [(2,)]


def test_consulta_proibida_nao_chega_ao_banco(executor):
    r = executor.executar("SELECT * FROM read_csv('x.csv')")
    assert not r.ok and r.erro.startswith("proibida")


def test_erro_de_sql_vira_resultado_com_erro(executor):
    r = executor.executar("SELECT coluna_que_nao_existe FROM escola")
    assert not r.ok and "erro" in r.erro


def test_timeout_mata_e_o_executor_continua_funcionando(executor):
    r = executor.executar(
        "WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM r WHERE n < 1e12) SELECT MAX(n) FROM r"
    )
    assert not r.ok and r.erro == "timeout"
    assert executor.executar("SELECT COUNT(*) FROM escola").linhas == [(4,)]


def test_limite_de_linhas(banco):
    with Executor(banco, tabelas={"escola"}, timeout_s=3, max_linhas=2) as ex:
        r = ex.executar("SELECT * FROM escola")
    assert not r.ok and r.erro == "linhas demais"


def test_extrair_sql_de_bloco_markdown():
    assert extrair_sql("Pensei.\n```sql\nSELECT 1\n```") == "SELECT 1"
    assert extrair_sql("SELECT 1") == "SELECT 1"
    assert extrair_sql("```sql\nSELECT 1\n```\n```sql\nSELECT 2\n```") is None
    assert extrair_sql("") is None


def test_extrair_sql_ignora_o_raciocinio_em_think():
    texto = "<think>Talvez:\n```sql\nSELECT 2\n```\nnão.</think>\n\n```sql\nSELECT 1\n```"
    assert extrair_sql(texto) == "SELECT 1"
    assert extrair_sql("<think>pensando sem terminar") is None


def test_recompensa_binaria_por_resultado(executor):
    ouro = "SELECT COUNT(*) FROM escola WHERE tp_dependencia = 2"
    assert (
        recompensa(
            "```sql\nSELECT SUM(CASE WHEN tp_dependencia = 2 THEN 1 ELSE 0 END) FROM escola\n```", ouro, executor
        )
        == 1.0
    )
    assert recompensa("```sql\nSELECT COUNT(*) FROM escola\n```", ouro, executor) == 0.0
    assert recompensa("não sei", ouro, executor) == 0.0
    assert recompensa("```sql\nDROP TABLE escola\n```", ouro, executor) == 0.0


def test_banco_recusa_arquivo_e_configuracao_mesmo_sem_a_politica(banco, tmp_path):
    segredo = tmp_path / "segredo.csv"
    segredo.write_text("a\n1\n")
    con = conectar(str(banco))
    for sql in (f"SELECT * FROM read_csv('{segredo.as_posix()}')", "SET enable_external_access = true"):
        with pytest.raises(duckdb.Error):
            con.execute(sql)
    with pytest.raises(duckdb.Error):
        con.execute("CREATE TABLE x (a INT)")
    con.close()
