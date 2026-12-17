import pytest

from censo_sql.politica import ConsultaProibida, validar

TABELAS = {"escola", "municipio"}


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT COUNT(*) FROM escola",
        "select co_entidade from escola where tp_dependencia = 2 limit 10",
        "WITH t AS (SELECT co_municipio, COUNT(*) n FROM escola GROUP BY 1) SELECT * FROM t ORDER BY n DESC",
        "SELECT m.no_municipio FROM escola e JOIN municipio m ON e.co_municipio = m.co_municipio",
        "SELECT 1 FROM escola UNION ALL SELECT 2 FROM municipio",
        "SELECT AVG(qt_mat_bas) FROM escola WHERE co_entidade IN (SELECT co_entidade FROM escola)",
    ],
)
def test_aceita_consultas_de_leitura(sql):
    assert validar(sql, TABELAS)


@pytest.mark.parametrize(
    "sql",
    [
        "",
        "DROP TABLE escola",
        "DELETE FROM escola",
        "INSERT INTO escola VALUES (1)",
        "UPDATE escola SET tp_dependencia = 1",
        "CREATE TABLE x AS SELECT * FROM escola",
        "ATTACH 'outro.db'",
        "COPY escola TO 'saida.csv'",
        "INSTALL httpfs",
        "LOAD httpfs",
        "PRAGMA database_list",
        "SET enable_external_access = true",
        "SELECT * FROM read_csv('c:/segredo.csv')",
        "SELECT * FROM 'c:/segredo.csv'",
        "SELECT * FROM read_text('c:/segredo.txt')",
        "SELECT * FROM glob('*')",
        "SELECT * FROM duckdb_settings()",
        "SELECT * FROM outra_tabela",
        "SELECT * FROM escola; DROP TABLE escola",
        "SELECT * FROM escola; SELECT 1",
        "SELECT getenv('HOME')",
        "SELECT * FROM range(10)",
    ],
)
def test_recusa_o_que_nao_e_leitura_das_tabelas_permitidas(sql):
    with pytest.raises(ConsultaProibida):
        validar(sql, TABELAS)


def test_cte_pode_ser_referenciada_pelo_nome():
    assert validar("WITH base AS (SELECT * FROM escola) SELECT COUNT(*) FROM base", TABELAS)


def test_comentario_depois_do_ponto_e_virgula_nao_conta_como_segunda_consulta():
    assert validar("SELECT COUNT(*) FROM escola WHERE tp_localizacao = 1;  -- Urbana", TABELAS)
    assert validar("SELECT 1 FROM escola;\n/* fim */", TABELAS)
    with pytest.raises(ConsultaProibida):
        validar("SELECT 1 FROM escola; -- x\nDROP TABLE escola", TABELAS)


@pytest.mark.parametrize(
    "lixo",
    [
        "SELECT sg_uf FROM escola WHERE sg_uf IN ('MG', 'PE', 'PA",  # resposta cortada no meio de uma string
        "SELECT \"coluna FROM escola",
        "SELECT * FROM escola WHERE x = $$",
        "```",
        "SELECT (((((",
        "WITH",
        "SELECT 1 FROM escola WHERE 'a' = '",
        "\x00\x01",
    ],
)
def test_saida_malformada_do_modelo_vira_consulta_proibida_e_nunca_outra_excecao(lixo):
    with pytest.raises(ConsultaProibida):
        validar(lixo, TABELAS)
