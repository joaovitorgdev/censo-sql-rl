"""Política de SQL: só aceita uma consulta de leitura sobre as tabelas permitidas.

É a primeira camada. A segunda é o DuckDB aberto só para leitura, sem acesso externo e com a
configuração travada (ver executor.py). O SQL vem de um modelo, então é tratado como não confiável.
"""

from collections.abc import Collection

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

# Funções que leem arquivos, rede, ambiente ou o estado do próprio banco.
_FUNCOES_PROIBIDAS = ("read_", "glob", "getenv", "duckdb_", "pragma_", "sniff_", "query", "parquet_", "iceberg_")
_RAIZES_DE_LEITURA = (exp.Select, exp.Union, exp.Intersect, exp.Except)


class ConsultaProibida(ValueError):
    pass


def validar(sql: str, tabelas: Collection[str]) -> str:
    """Devolve o SQL normalizado, ou levanta ConsultaProibida."""
    try:
        # "SELECT ...;  -- comentário" gera um nó Semicolon só com o comentário: não é uma segunda consulta
        comandos = [c for c in sqlglot.parse(sql, read="duckdb") if c is not None and not isinstance(c, exp.Semicolon)]
    except (SqlglotError, IndexError) as erro:  # IndexError: o tokenizador do sqlglot em entrada cortada
        raise ConsultaProibida(f"não é SQL válido: {erro}") from None
    if len(comandos) != 1:
        raise ConsultaProibida("precisa ser exatamente uma consulta")
    arvore = comandos[0]
    if not isinstance(arvore, _RAIZES_DE_LEITURA):
        raise ConsultaProibida(f"só leitura: {type(arvore).__name__}")

    permitidas = {t.lower() for t in tabelas} | {cte.alias_or_name.lower() for cte in arvore.find_all(exp.CTE)}
    for no in arvore.walk():
        if isinstance(no, (exp.Command, exp.Pragma, exp.Set, exp.Copy, exp.Attach, exp.Create, exp.Drop)):
            raise ConsultaProibida(f"comando proibido: {type(no).__name__}")
        if isinstance(no, exp.Table):
            if not isinstance(no.this, exp.Identifier) or no.this.quoted and not no.name.isidentifier():
                raise ConsultaProibida("FROM só aceita nomes de tabela")
            if no.name.lower() not in permitidas:
                raise ConsultaProibida(f"tabela fora do esquema: {no.name}")
        if isinstance(no, exp.Func):
            nome = (no.name if isinstance(no, exp.Anonymous) else no.sql_name()).lower()
            if nome.startswith(_FUNCOES_PROIBIDAS):
                raise ConsultaProibida(f"função proibida: {nome}")
    return arvore.sql(dialect="duckdb")
