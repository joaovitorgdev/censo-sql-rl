"""Junta autoria e anotação independente: entra no teste só a pergunta em que os dois SQLs dão o mesmo resultado.

Uso: uv run python benchmark/consolidar.py
Saída: benchmark/teste.jsonl (concordantes), benchmark/divergencias.jsonl e o resumo da concordância.
"""

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from censo_sql.benchmark import TABELAS, carregar_jsonl, concorda, problemas_do_ouro  # noqa: E402
from censo_sql.executor import Executor  # noqa: E402

PASTA = Path(__file__).parent
RODIZIO = {"claude": "codex", "codex": "agy", "agy": "claude"}  # autor -> anotador
# Divergências arbitradas a favor do autor, com o motivo. As demais divergências ficam fora do teste.
ARBITRADAS = {
    "C-065": "sigla × nome da UF; a convenção (adicionada depois da anotação) manda usar a sigla",
    "C-072": "sigla × nome da UF; a convenção manda usar a sigla",
    "X-027": "sigla × nome da UF; a convenção manda usar a sigla",
    "X-030": "sigla × nome da UF; a convenção manda usar a sigla",
    "X-032": "sigla × nome da UF; a convenção manda usar a sigla",
    "X-037": "sigla × nome da UF; a convenção manda usar a sigla",
    "C-052": "o anotador somou a população uma vez por escola (junção antes da soma)",
    "C-032": "a pergunta conta escolas; o JOIN interno do anotador descarta escolas sem registro de matrícula",
}


def anotacoes(anotador: str) -> dict[str, str]:
    linhas = (PASTA / "anotacao" / f"{anotador}.jsonl").read_text(encoding="utf-8").splitlines()
    pares = (json.loads(x) for x in linhas if x.strip() and not x.strip().startswith("```"))
    return {p["id"]: p["sql"] for p in pares}


def main() -> None:
    aprovadas, divergentes, por_autor = [], [], Counter()
    with Executor(PASTA.parent / "dados" / "censo.duckdb", TABELAS, timeout_s=30) as ex:
        for autor, anotador in RODIZIO.items():
            segunda = anotacoes(anotador)
            for item in carregar_jsonl(PASTA / "autores" / f"{autor}.jsonl"):
                if problemas_do_ouro(item["sql"], ex):
                    continue
                outra = segunda.get(item["id"])
                ok = outra is not None and concorda(item["sql"], outra, ex)
                arbitrada = not ok and item["id"] in ARBITRADAS
                por_autor[(autor, ok)] += 1
                destino = aprovadas if ok or arbitrada else divergentes
                destino.append(
                    {
                        **item,
                        "autor": autor,
                        "anotador": anotador,
                        **({} if ok else {"sql_anotador": outra}),
                        **({"arbitragem": ARBITRADAS[item["id"]]} if arbitrada else {}),
                    }
                )
    for nome, itens in (("teste", aprovadas), ("divergencias", divergentes)):
        (PASTA / f"{nome}.jsonl").write_text(
            "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in itens), encoding="utf-8"
        )
    total = len(aprovadas) + len(divergentes)
    concordantes = len(aprovadas) - len(ARBITRADAS)
    print(
        f"concordância: {concordantes}/{total} = {concordantes / total:.1%}; arbitradas: {len(ARBITRADAS)}; "
        f"teste final: {len(aprovadas)}"
    )
    for autor in RODIZIO:
        sim, nao = por_autor[(autor, True)], por_autor[(autor, False)]
        print(f"  autor {autor} (anotado por {RODIZIO[autor]}): {sim}/{sim + nao}")
    print("aprovadas por categoria:", dict(Counter(i["categoria"] for i in aprovadas)))


if __name__ == "__main__":
    main()
