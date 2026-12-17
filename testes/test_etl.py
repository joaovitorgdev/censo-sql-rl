import json

import duckdb
import pytest

from censo_sql.esquema import esquema
from censo_sql.etl import ARQUIVOS, COLUNAS, construir

ESCOLAS = [  # co_entidade, sg_uf, co_municipio, qt_desktop_aluno
    (1, "RR", 1400100, 10),
    (2, "RR", 1400100, 88888),
    (3, "AP", 1600303, 5),
    (4, "MG", 3106200, 7),
    (5, None, 1400100, 1),  # escola sem UF no CSV, como uma de 2025
]


@pytest.fixture
def origem(tmp_path):
    def gravar(tabela, linhas):
        colunas = COLUNAS[tabela]
        texto = (
            ";".join(colunas)
            + "\n"
            + "\n".join(
                ";".join(str(linha.get(c, 0) if linha.get(c, 0) is not None else "") for c in colunas)
                for linha in linhas
            )
        )
        (tmp_path / f"Tabela_{ARQUIVOS[tabela]}_2025_V2.csv").write_bytes(texto.encode("latin-1"))

    escolas = [
        {
            "CO_ENTIDADE": e,
            "SG_UF": uf,
            "NO_REGIAO": uf and "Norte",
            "CO_MUNICIPIO": m,
            "NO_MUNICIPIO": "São João",
            "QT_DESKTOP_ALUNO": d,
        }
        for e, uf, m, d in ESCOLAS
    ]
    gravar("escola", escolas)
    for tabela in ("matricula", "docente", "turma"):
        gravar(tabela, [{"CO_ENTIDADE": e} for e, *_ in ESCOLAS])
    (tmp_path / "populacao_municipios_2025.json").write_text(json.dumps({"1400100": 413406, "1600303": 442933}))
    return tmp_path


def test_constroi_banco_com_recorte_por_uf_e_valor_extremo_vira_null(origem, tmp_path):
    banco = tmp_path / "censo.duckdb"
    construir(
        banco, origem, ufs=["RR", "AP"], comentarios={("escola", "tp_dependencia"): "Dependência. Valores: 1=Federal"}
    )
    con = duckdb.connect(str(banco), read_only=True)
    assert con.execute("SELECT co_entidade, qt_desktop_aluno FROM escola ORDER BY 1").fetchall() == [
        (1, 10),
        (2, None),
        (3, 5),
    ]
    assert con.execute("SELECT count(*) FROM matricula").fetchone() == (3,)
    assert con.execute("SELECT co_municipio, co_uf, no_municipio, populacao FROM municipio ORDER BY 1").fetchall() == [
        (1400100, 14, "São João", 413406),
        (1600303, 16, "São João", 442933),
    ]
    con.close()
    texto = esquema(str(banco))
    assert "tp_dependencia BIGINT -- Dependência. Valores: 1=Federal" in texto
    assert "duckdb_" not in texto
    assert "# municipio" in texto and "populacao" in texto and "escola.co_municipio = municipio.co_municipio" in texto


def test_coluna_ausente_no_csv_falha_com_mensagem_clara(origem, tmp_path):
    (origem / "Tabela_Turma_2025_V2.csv").write_bytes(b"CO_ENTIDADE;QT_TUR_BAS\n1;2\n")
    with pytest.raises(ValueError, match="turma: colunas ausentes"):
        construir(tmp_path / "x.duckdb", origem)


def test_escola_sem_uf_herda_uf_e_regiao_do_municipio(origem, tmp_path):
    banco = tmp_path / "censo.duckdb"
    construir(banco, origem)
    con = duckdb.connect(str(banco), read_only=True)
    assert con.execute("SELECT sg_uf, no_regiao FROM escola WHERE co_entidade = 5").fetchall() == [("RR", "Norte")]
    con.close()
