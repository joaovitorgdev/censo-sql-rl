"""Compara dois modelos nas mesmas perguntas com o teste de McNemar exato (pareado no EX de cada item).

Uso: uv run python -m censo_sql.comparar resultados/A_teste.jsonl resultados/B_teste.jsonl
"""

import json
import math
import sys
from pathlib import Path


def mcnemar(a: list[bool], b: list[bool]) -> tuple[int, int, float]:
    """(só A acerta, só B acerta, p bicaudal exato). Itens em que os dois empatam não informam."""
    so_a = sum(x and not y for x, y in zip(a, b, strict=True))
    so_b = sum(y and not x for x, y in zip(a, b, strict=True))
    n = so_a + so_b
    if n == 0:
        return (0, 0, 1.0)
    cauda = sum(math.comb(n, i) for i in range(min(so_a, so_b) + 1)) / 2**n
    return (so_a, so_b, min(1.0, 2 * cauda))


def _ex_por_id(caminho: Path) -> dict[str, bool]:
    linhas = caminho.read_text(encoding="utf-8").splitlines()
    return {r["id"]: bool(r["ex"]) for r in map(json.loads, filter(str.strip, linhas))}


def main() -> None:
    caminho_a, caminho_b = map(Path, sys.argv[1:3])
    ex_a, ex_b = _ex_por_id(caminho_a), _ex_por_id(caminho_b)
    if not ex_a or ex_a.keys() != ex_b.keys():
        sys.exit("os dois arquivos precisam ter as mesmas perguntas, e ao menos uma")
    ids = sorted(ex_a)
    so_a, so_b, p = mcnemar([ex_a[i] for i in ids], [ex_b[i] for i in ids])
    n = len(ids)
    print(
        f"{caminho_a.stem}: {sum(ex_a.values()) / n:.1%} | {caminho_b.stem}: {sum(ex_b.values()) / n:.1%} | "
        f"só A acerta {so_a}, só B acerta {so_b}, McNemar exato p = {p:.4f} (n={n})"
    )


if __name__ == "__main__":
    main()
