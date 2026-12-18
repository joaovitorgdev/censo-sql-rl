"""Decompõe os erros de uma avaliação: sem SQL, SQL proibido, erro de execução, timeout ou resultado errado.

Uso: uv run python -m censo_sql.erros resultados/Qwen3-1.7B_teste.jsonl [mais arquivos...]
"""

import json
import sys
from collections import Counter
from pathlib import Path

from .benchmark import TABELAS
from .executor import Executor, Resultado


def tipo_do_erro(sql_previsto: str | None, resultado: Resultado | None) -> str:
    if sql_previsto is None:
        return "sem_sql"
    assert resultado is not None
    if resultado.ok:
        return "resultado_errado"
    for prefixo, tipo in (("proibida", "proibida"), ("timeout", "timeout"), ("linhas demais", "linhas_demais")):
        if resultado.erro.startswith(prefixo):
            return tipo
    return "erro_execucao"


def decompor(caminho: Path, executor: Executor) -> Counter:
    itens = [json.loads(x) for x in caminho.read_text(encoding="utf-8").splitlines() if x.strip()]
    tipos = Counter(acerto=sum(bool(i["ex"]) for i in itens))
    for i in itens:
        if not i["ex"]:
            sql = i["sql_previsto"]
            tipos[tipo_do_erro(sql, executor.executar(sql) if sql else None)] += 1
    return tipos


def main() -> None:
    with Executor("dados/censo.duckdb", TABELAS, timeout_s=30) as executor:
        for caminho in map(Path, sys.argv[1:]):
            tipos = decompor(caminho, executor)
            total = sum(tipos.values())
            print(caminho.stem, " | ".join(f"{t} {n} ({n / total:.0%})" for t, n in tipos.most_common()))


if __name__ == "__main__":
    main()
