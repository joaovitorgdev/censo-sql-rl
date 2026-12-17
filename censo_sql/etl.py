"""Monta o banco DuckDB a partir dos CSVs do Censo Escolar 2025 (INEP) e da população do IBGE.

Mantém os nomes originais do INEP (em minúsculas) e os códigos numéricos: o significado dos códigos vai no
comentário de cada coluna, que o esquema do prompt mostra ao modelo (esquema.py).

Uso: uv run python -m censo_sql.etl [--ufs RR AP] [--destino dados/censo.duckdb]
"""

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

import duckdb

ORIGEM = Path("dados/bruto/censo_2025")
VALOR_EXTREMO = 88888  # o INEP marca contagens extremas com 88888: vira NULL

COLUNAS = {
    "escola": [
        "CO_ENTIDADE", "NO_ENTIDADE", "CO_REGIAO", "NO_REGIAO", "CO_UF", "SG_UF", "NO_UF", "CO_MUNICIPIO",
        "NO_MUNICIPIO", "TP_DEPENDENCIA", "TP_CATEGORIA_ESCOLA_PRIVADA", "TP_LOCALIZACAO",
        "TP_LOCALIZACAO_DIFERENCIADA", "TP_SITUACAO_FUNCIONAMENTO",
        "IN_AGUA_POTAVEL", "IN_ENERGIA_REDE_PUBLICA", "IN_ESGOTO_REDE_PUBLICA", "IN_LIXO_SERVICO_COLETA",
        "IN_BANHEIRO", "IN_BANHEIRO_PNE", "IN_BIBLIOTECA", "IN_SALA_LEITURA", "IN_LABORATORIO_CIENCIAS",
        "IN_LABORATORIO_INFORMATICA", "IN_QUADRA_ESPORTES", "IN_PARQUE_INFANTIL", "IN_REFEITORIO", "IN_COZINHA",
        "IN_SALA_PROFESSOR", "IN_SALA_ATENDIMENTO_ESPECIAL", "IN_ACESSIBILIDADE_RAMPAS",
        "IN_ACESSIBILIDADE_INEXISTENTE",
        "QT_SALAS_UTILIZADAS", "QT_SALAS_UTILIZA_CLIMATIZADAS", "IN_COMPUTADOR", "QT_DESKTOP_ALUNO",
        "QT_COMP_PORTATIL_ALUNO", "QT_TABLET_ALUNO", "IN_INTERNET", "IN_INTERNET_ALUNOS", "IN_BANDA_LARGA",
        "IN_ALIMENTACAO", "QT_PROF_PSICOLOGO", "QT_PROF_BIBLIOTECARIO", "IN_EDUCACAO_INDIGENA",
        "IN_ORGAO_GREMIO_ESTUDANTIL", "IN_REGULAR", "IN_EJA", "IN_PROFISSIONALIZANTE", "IN_MEDIACAO_EAD",
    ],
    "matricula": [
        "CO_ENTIDADE", "QT_MAT_BAS", "QT_MAT_INF", "QT_MAT_INF_CRE", "QT_MAT_INF_PRE", "QT_MAT_FUND",
        "QT_MAT_FUND_AI", "QT_MAT_FUND_AF", "QT_MAT_MED", "QT_MAT_PROF", "QT_MAT_EJA", "QT_MAT_ESP",
        "QT_MAT_BAS_FEM", "QT_MAT_BAS_MASC", "QT_MAT_BAS_BRANCA", "QT_MAT_BAS_PRETA", "QT_MAT_BAS_PARDA",
        "QT_MAT_BAS_INDIGENA", "QT_MAT_BAS_INT", "QT_MAT_BAS_N", "QT_MAT_BAS_EAD", "QT_TRANSP_PUBLICO",
    ],
    "docente": ["CO_ENTIDADE", "QT_DOC_BAS", "QT_DOC_INF", "QT_DOC_FUND", "QT_DOC_MED", "QT_DOC_PROF", "QT_DOC_EJA"],
    "turma": ["CO_ENTIDADE", "QT_TUR_BAS", "QT_TUR_INF", "QT_TUR_FUND", "QT_TUR_MED", "QT_TUR_PROF", "QT_TUR_EJA"],
}  # fmt: skip
ARQUIVOS = {"escola": "Escola", "matricula": "Matricula", "docente": "Docente", "turma": "Turma"}
ABAS = {"escola": "Tabela_de_Escola", "matricula": "Tabela_de_Matrícula", "docente": "Tabela_de_Docente",
        "turma": "Tabela_de_Turma"}  # fmt: skip
COMENTARIOS_EXTRAS = {
    ("municipio", "co_municipio"): "Código IBGE do município",
    ("municipio", "no_municipio"): "Nome do município",
    ("municipio", "co_uf"): "Código IBGE da UF",
    ("municipio", "sg_uf"): "Sigla da UF",
    ("municipio", "no_uf"): "Nome da UF",
    ("municipio", "populacao"): "População estimada pelo IBGE em 2025",
}


def _csv(origem: Path, tabela: str) -> str:
    candidatos = sorted(origem.glob(f"Tabela_{ARQUIVOS[tabela]}_2025*.csv"))
    if not candidatos:
        raise FileNotFoundError(f"falta o CSV de {tabela} em {origem}; rode dados/baixar.py")
    return candidatos[0].as_posix()


def _select(con: duckdb.DuckDBPyConnection, origem: Path, tabela: str) -> str:
    leitura = f"read_csv('{_csv(origem, tabela)}', delim=';', header=true, encoding='latin-1', sample_size=-1)"
    existentes = set(con.sql(f"SELECT * FROM {leitura} LIMIT 0").columns)
    faltando = [c for c in COLUNAS[tabela] if c not in existentes]
    if faltando:
        raise ValueError(f"{tabela}: colunas ausentes no CSV: {faltando}")
    expressoes = [
        (f"nullif({c}, {VALOR_EXTREMO})" if tabela == "escola" and c.startswith("QT_") else c) + f" AS {c.lower()}"
        for c in COLUNAS[tabela]
    ]
    return f"SELECT {', '.join(expressoes)} FROM {leitura}"


def ler_dicionario(xlsx: Path) -> dict[tuple[str, str], str]:
    """Descrição e categorias de cada coluna, do dicionário de dados do INEP."""
    import openpyxl

    livro = openpyxl.load_workbook(xlsx, read_only=True)
    comentarios = {}
    for tabela, aba in ABAS.items():
        for linha in livro[aba].iter_rows(values_only=True):
            linha = tuple(linha) + (None,) * 6
            nome, descricao, categorias = linha[1], linha[2], linha[5]
            if not isinstance(nome, str) or nome.upper() not in COLUNAS[tabela] or not descricao:
                continue
            texto = " ".join(str(descricao).split())
            if categorias:
                valores = "; ".join(v.strip().replace(" - ", "=", 1) for v in str(categorias).splitlines() if v.strip())
                texto += f". Valores: {valores}"
            comentarios[(tabela, nome.lower())] = texto
    return comentarios


def construir(
    destino: Path,
    origem: Path = ORIGEM,
    ufs: Sequence[str] | None = None,
    comentarios: dict[tuple[str, str], str] | None = None,
) -> None:
    destino.unlink(missing_ok=True)
    con = duckdb.connect(str(destino))
    filtro = f"WHERE sg_uf IN ({', '.join(repr(u) for u in ufs)})" if ufs else ""
    con.execute(f"CREATE TABLE escola AS SELECT * FROM ({_select(con, origem, 'escola')}) {filtro}")
    # há escola sem UF nem região no CSV: completa com os dados das outras escolas do mesmo município
    con.execute("""
        UPDATE escola e SET co_uf = r.co_uf, sg_uf = r.sg_uf, no_uf = r.no_uf, co_regiao = r.co_regiao,
                            no_regiao = r.no_regiao, no_municipio = r.no_municipio
        FROM (SELECT co_municipio, any_value(co_uf) AS co_uf, any_value(sg_uf) AS sg_uf, any_value(no_uf) AS no_uf,
                     any_value(co_regiao) AS co_regiao, any_value(no_regiao) AS no_regiao,
                     any_value(no_municipio) AS no_municipio
              FROM escola WHERE sg_uf IS NOT NULL AND no_regiao IS NOT NULL GROUP BY co_municipio) r
        WHERE e.co_municipio = r.co_municipio AND (e.sg_uf IS NULL OR e.no_regiao IS NULL)
    """)
    for tabela in ("matricula", "docente", "turma"):
        con.execute(
            f"CREATE TABLE {tabela} AS SELECT * FROM ({_select(con, origem, tabela)}) "
            "WHERE co_entidade IN (SELECT co_entidade FROM escola)"
        )
    populacao = json.loads((origem / "populacao_municipios_2025.json").read_text(encoding="utf-8"))
    con.execute("CREATE TEMP TABLE pop (co_municipio BIGINT, populacao BIGINT)")
    con.executemany("INSERT INTO pop VALUES (?, ?)", [(int(k), v) for k, v in populacao.items()])
    # nome e UF vêm das escolas; uma escola de 2025 está sem UF, então a UF sai do próprio código IBGE
    con.execute("""
        CREATE TABLE municipio AS
        SELECT e.co_municipio, max(e.no_municipio) AS no_municipio, e.co_municipio // 100000 AS co_uf,
               max(e.sg_uf) AS sg_uf, max(e.no_uf) AS no_uf, any_value(p.populacao) AS populacao
        FROM escola e LEFT JOIN pop p USING (co_municipio)
        GROUP BY e.co_municipio
    """)
    for (tabela, coluna), texto in {**(comentarios or {}), **COMENTARIOS_EXTRAS}.items():
        con.execute(f"COMMENT ON COLUMN {tabela}.{coluna} IS {_literal(texto)}")
    con.close()


def _literal(texto: str) -> str:
    return "'" + texto.replace("'", "''") + "'"


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--destino", type=Path, default=Path("dados/censo.duckdb"))
    args.add_argument("--ufs", nargs="*", help="só estas UFs (para a amostra dos testes)")
    a = args.parse_args()
    dicionario = next(ORIGEM.glob("dicion*.xlsx"))
    construir(a.destino, ufs=a.ufs, comentarios=ler_dicionario(dicionario))
    con = duckdb.connect(str(a.destino), read_only=True)
    for t in ("escola", "matricula", "docente", "turma", "municipio"):
        print(t, con.execute(f"SELECT count(*) FROM {t}").fetchone()[0])


if __name__ == "__main__":
    main()
