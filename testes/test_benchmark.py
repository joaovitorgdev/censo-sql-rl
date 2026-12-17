import pytest

from censo_sql.benchmark import carregar_jsonl, concorda, problemas_do_ouro
from censo_sql.executor import Executor

TABELAS = {"escola", "matricula", "docente", "turma", "municipio"}


@pytest.fixture(scope="module")
def executor():
    with Executor("testes/dados/amostra_rr_ap.duckdb", TABELAS, timeout_s=10) as ex:
        yield ex


def test_carregar_aceita_cerca_de_markdown_e_ignora_linhas_vazias(tmp_path):
    arquivo = tmp_path / "a.jsonl"
    arquivo.write_text(
        "```json\n"
        '{"id": "C-001", "categoria": "contagem", "dificuldade": "facil", "pergunta": "p?", "sql": "SELECT 1"}\n'
        "\n```\n",
        encoding="utf-8",
    )
    assert carregar_jsonl(arquivo) == [
        {"id": "C-001", "categoria": "contagem", "dificuldade": "facil", "pergunta": "p?", "sql": "SELECT 1"}
    ]


def test_carregar_recusa_linha_sem_campo_obrigatorio(tmp_path):
    arquivo = tmp_path / "a.jsonl"
    arquivo.write_text('{"id": "C-001", "pergunta": "p?"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="C-001"):
        carregar_jsonl(arquivo)


def test_problemas_do_ouro(executor):
    assert problemas_do_ouro("SELECT count(*) FROM escola", executor) is None
    assert "linhas" in problemas_do_ouro("SELECT co_entidade FROM escola", executor)  # 1913 linhas > 30
    assert "vazio" in problemas_do_ouro("SELECT co_entidade FROM escola WHERE sg_uf = 'XX'", executor)
    assert "erro" in problemas_do_ouro("SELECT nada FROM escola", executor)
    assert "proibida" in problemas_do_ouro("DROP TABLE escola", executor)


def test_concorda_compara_pelo_resultado(executor):
    a = "SELECT count(*) FROM escola WHERE sg_uf = 'RR'"
    assert concorda(a, "SELECT sum(CASE WHEN sg_uf = 'RR' THEN 1 ELSE 0 END) FROM escola", executor)
    assert not concorda(a, "SELECT count(*) FROM escola", executor)
    # ordem só conta quando as duas consultas pedem ordem
    por_uf = "SELECT sg_uf, count(*) FROM escola GROUP BY 1"
    assert concorda(por_uf + " ORDER BY 1", por_uf + " ORDER BY 1 DESC", executor) is False
    assert concorda(por_uf, por_uf + " ORDER BY 1 DESC", executor)
    assert not concorda(a, "SELECT nada", executor)
