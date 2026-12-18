"""Ferramentas do benchmark: carregar perguntas, validar o SQL ouro e medir a concordância entre anotadores."""

import json
from pathlib import Path

from .executor import Executor
from .metricas import pede_ordem, resultados_iguais

CAMPOS = ("id", "categoria", "dificuldade", "pergunta", "sql")
MAX_LINHAS_OURO = 30


def carregar_jsonl(caminho: Path, campos: tuple[str, ...] = CAMPOS) -> list[dict]:
    """Uma pergunta por linha. Tolera a cerca ```json que alguns modelos põem em volta."""
    itens = []
    for linha in Path(caminho).read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("```"):
            continue
        item = json.loads(linha)
        faltando = [c for c in campos if not item.get(c)]
        if faltando:
            raise ValueError(f"{item.get('id', '?')}: faltam os campos {faltando}")
        itens.append({c: item[c] for c in campos})
    return itens


def problemas_do_ouro(sql: str, executor: Executor) -> str | None:
    r = executor.executar(sql)
    if not r.ok:
        return r.erro
    if not r.linhas:
        return "resultado vazio"
    if len(r.linhas) > MAX_LINHAS_OURO:
        return f"{len(r.linhas)} linhas (máximo {MAX_LINHAS_OURO})"
    return None


def concorda(sql_a: str, sql_b: str, executor: Executor) -> bool:
    """Duas anotações independentes da mesma pergunta devolvem o mesmo resultado?"""
    a, b = executor.executar(sql_a), executor.executar(sql_b)
    if not (a.ok and b.ok):
        return False
    try:
        ordenado = pede_ordem(sql_a) and pede_ordem(sql_b)
    except Exception:  # noqa: BLE001 - SQL que o sqlglot não entende não tem ordem confiável
        ordenado = False
    return resultados_iguais(a.linhas, b.linhas, ordenado)


TABELAS = ("escola", "matricula", "docente", "turma", "municipio")


def main() -> None:
    import argparse
    import collections

    args = argparse.ArgumentParser(description="Valida o SQL ouro de arquivos JSONL de perguntas.")
    args.add_argument("arquivos", nargs="+", type=Path)
    args.add_argument("--banco", default="dados/censo.duckdb")
    a = args.parse_args()
    with Executor(a.banco, TABELAS, timeout_s=30) as ex:
        for arquivo in a.arquivos:
            itens = carregar_jsonl(arquivo)
            ruins = [(i["id"], p) for i in itens if (p := problemas_do_ouro(i["sql"], ex))]
            por_categoria = collections.Counter(i["categoria"] for i in itens)
            print(f"{arquivo.name}: {len(itens)} perguntas, {len(ruins)} com problema; {dict(por_categoria)}")
            for id_, problema in ruins:
                print(f"  {id_}: {problema[:160]}")


if __name__ == "__main__":
    main()
