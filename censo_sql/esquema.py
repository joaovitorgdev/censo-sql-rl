"""Esquema compacto para o prompt, no espírito do M-Schema (XiYan-SQL): tabela, coluna, tipo e significado."""

import duckdb

CHAVES = [
    "matricula.co_entidade = escola.co_entidade",
    "docente.co_entidade = escola.co_entidade",
    "turma.co_entidade = escola.co_entidade",
    "escola.co_municipio = municipio.co_municipio",
]


def esquema(caminho: str) -> str:
    con = duckdb.connect(caminho, read_only=True)
    linhas = con.execute(
        "SELECT table_name, column_name, data_type, comment FROM duckdb_columns() "
        "WHERE schema_name = 'main' AND NOT internal ORDER BY table_name, column_index"
    ).fetchall()
    con.close()
    blocos: dict[str, list[str]] = {}
    for tabela, coluna, tipo, comentario in linhas:
        blocos.setdefault(tabela, []).append(f"  {coluna} {tipo}" + (f" -- {comentario}" if comentario else ""))
    partes = [f"# {tabela}\n" + "\n".join(colunas) for tabela, colunas in blocos.items()]
    return "\n\n".join(partes) + "\n\n# chaves\n" + "\n".join(f"  {c}" for c in CHAVES)
