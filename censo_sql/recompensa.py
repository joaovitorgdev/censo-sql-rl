"""Recompensa do GRPO: 1.0 se a consulta do modelo devolve o mesmo resultado da consulta ouro, senão 0.0.

Binária de propósito: bônus de formato ou de comprimento viram atalho para o modelo (reward hacking).
"""

import re
from functools import lru_cache

from .executor import Executor, Resultado
from .metricas import pede_ordem, resultados_iguais

_BLOCO = re.compile(r"```(?:sql)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)


def extrair_sql(texto: str) -> str | None:
    """Exatamente um bloco ```sql```; sem bloco, o texto inteiro. Mais de um bloco é ambíguo: None.
    O raciocínio do modo "pensar" (<think>...</think>) não conta; raciocínio sem fim é resposta cortada."""
    if "<think>" in texto:
        if "</think>" not in texto:
            return None
        texto = texto.rsplit("</think>", 1)[1]
    blocos = _BLOCO.findall(texto)
    if len(blocos) > 1:
        return None
    sql = (blocos[0] if blocos else texto).strip().rstrip(";").strip()
    return sql or None


@lru_cache(maxsize=4096)
def _ouro(executor: Executor, sql_ouro: str) -> tuple[Resultado, bool]:
    return executor.executar(sql_ouro), pede_ordem(sql_ouro)


def recompensa(texto_modelo: str, sql_ouro: str, executor: Executor) -> float:
    sql = extrair_sql(texto_modelo)
    if sql is None:
        return 0.0
    ouro, ordenado = _ouro(executor, sql_ouro)
    if not ouro.ok:
        raise ValueError(f"a consulta ouro falhou: {ouro.erro} | {sql_ouro}")
    previsto = executor.executar(sql)
    return 1.0 if previsto.ok and resultados_iguais(ouro.linhas, previsto.linhas, ordenado) else 0.0
