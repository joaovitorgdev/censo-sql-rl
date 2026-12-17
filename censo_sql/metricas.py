"""Acurácia de execução (EX): o resultado da consulta prevista é igual ao da consulta ouro?

Regras, porque "igual" precisa ser explícito:
- sem ORDER BY externo na consulta ouro, as linhas são um multiconjunto (ordem não importa, duplicata conta);
- a ordem das colunas não importa, só o conteúdo de cada coluna;
- números inteiros se comparam exatamente (3 == 3.0); os demais com 6 algarismos significativos;
- NULL só é igual a NULL; texto não vira número; booleano não é inteiro.
"""

import math
from collections import Counter
from collections.abc import Sequence
from decimal import Decimal

import sqlglot
from sqlglot import exp

_CASAS = 6  # dígitos significativos na comparação numérica


def _normalizar(valor: object) -> tuple:
    if valor is None:
        return ("null",)
    if isinstance(valor, bool):
        return ("bool", valor)
    if isinstance(valor, (int, float, Decimal)):
        numero = float(valor)
        if math.isnan(numero):
            return ("nan",)
        if math.isinf(numero):
            return ("num", numero)
        if numero.is_integer() and abs(numero) < 2**53:
            return ("num", int(valor))  # contagens se comparam exatamente: 46018380 != 46018381
        return ("num", float(f"{numero:.{_CASAS}g}"))
    if isinstance(valor, str):
        return ("txt", valor)
    return ("outro", str(valor))


def _canonico(linhas: Sequence[Sequence[object]]) -> list[tuple]:
    normal = [tuple(_normalizar(v) for v in linha) for linha in linhas]
    if not normal:
        return []
    # reordena as colunas por uma assinatura do conteúdo, para a ordem das colunas não importar
    colunas = list(zip(*normal, strict=True))
    ordem = sorted(range(len(colunas)), key=lambda i: sorted(map(repr, colunas[i])))
    return [tuple(linha[i] for i in ordem) for linha in normal]


def resultados_iguais(ouro: Sequence[Sequence[object]], previsto: Sequence[Sequence[object]], ordenado: bool) -> bool:
    if len(ouro) != len(previsto):
        return False
    if ouro and len(ouro[0]) != len(previsto[0]):
        return False
    a, b = _canonico(ouro), _canonico(previsto)
    return a == b if ordenado else Counter(a) == Counter(b)


def pede_ordem(sql: str) -> bool:
    """A consulta tem ORDER BY no nível mais externo?"""
    arvore = sqlglot.parse_one(sql, read="duckdb")
    return arvore.args.get("order") is not None if isinstance(arvore, exp.Query) else False
