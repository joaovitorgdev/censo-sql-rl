"""Cura das perguntas novas escritas por agentes (Codex, Antigravity), fora dos templates do sintetico.py.

1. validar: o SQL passa na política, roda, devolve de 1 a 30 linhas e não repete teste, treino ou outro lote.
2. concordar: outro agente escreve o SQL da mesma pergunta sem ver o primeiro; fica só o que dá o mesmo resultado.
3. dividir: separa teste congelado, SFT e pool do GRPO pelo hash do id (fixo, sem escolha manual).

Uso:
  python -m censo_sql.curar validar lote.jsonl saida.jsonl [outros_lotes.jsonl ...]
  python -m censo_sql.curar concordar perguntas.jsonl anotacao.jsonl saida.jsonl
  python -m censo_sql.curar dividir saida_dir aprovadas.jsonl [...]
"""

import hashlib
import json
import sys
from pathlib import Path

from .benchmark import TABELAS, concorda, problemas_do_ouro
from .executor import Executor
from .politica import validar as validar_sql
from .sintetico import normalizar_pergunta, normalizar_sql

JA_USADOS = ("benchmark/teste.jsonl", "dados/treino.jsonl", "dados/dev.jsonl")
FATIAS = (("teste", 0.30), ("sft", 0.80), ("grpo", 1.00))  # 30% teste, 50% SFT, 20% pool do GRPO


def ler(caminho: str | Path) -> list[dict]:
    """JSONL tolerante: ignora cercas, vírgulas soltas e linhas quebradas que os agentes às vezes escrevem."""
    itens = []
    for linha in Path(caminho).read_text(encoding="utf-8").splitlines():
        linha = linha.strip().rstrip(",")
        if linha.startswith("{"):
            try:
                itens.append(json.loads(linha))
            except json.JSONDecodeError:
                pass
    return itens


def gravar(caminho: str | Path, itens: list[dict]) -> None:
    Path(caminho).write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in itens), encoding="utf-8")


def validar(lote: Path, outros: list[Path], ex: Executor) -> tuple[list[dict], dict[str, int]]:
    vistas_p, vistas_s = set(), set()
    for arq in [*JA_USADOS, *outros]:
        for i in ler(arq):
            vistas_p.add(normalizar_pergunta(i["pergunta"]))
            vistas_s.add(normalizar_sql(i["sql"]))
    boas, descartes = [], {}
    for n, i in enumerate(ler(lote)):
        try:
            validar_sql(i["sql"], TABELAS)
            motivo = problemas_do_ouro(i["sql"], ex)
        except Exception as e:  # noqa: BLE001 - qualquer falha descarta a pergunta
            motivo = type(e).__name__
        p, s = normalizar_pergunta(i.get("pergunta", "")), normalizar_sql(i.get("sql", ""))
        if not motivo and (p in vistas_p or s in vistas_s):
            motivo = "repetida"
        if motivo:
            chave = "linhas demais" if "linhas (máximo" in motivo else motivo[:40]
            descartes[chave] = descartes.get(chave, 0) + 1
            continue
        vistas_p.add(p)
        vistas_s.add(s)
        boas.append({"id": f"{lote.stem}-{n:03d}", "categoria": i["categoria"], "pergunta": i["pergunta"],
                     "sql": i["sql"]})  # fmt: skip
    return boas, descartes


def concordar(perguntas: list[dict], anotacao: list[dict], ex: Executor) -> list[dict]:
    segundo = {a["id"]: a["sql"] for a in anotacao if a.get("id") and a.get("sql")}
    return [{**p, "anotador_sql": segundo[p["id"]]} for p in perguntas
            if p["id"] in segundo and concorda(p["sql"], segundo[p["id"]], ex)]  # fmt: skip


def fatia(id_: str) -> str:
    x = int(hashlib.sha256(id_.encode()).hexdigest()[:8], 16) / 2**32
    return next(nome for nome, limite in FATIAS if x < limite)


def main() -> None:
    cmd, *args = sys.argv[1:]
    if cmd == "dividir":
        destino, *arquivos = args
        partes: dict[str, list[dict]] = {nome: [] for nome, _ in FATIAS}
        for arq in arquivos:
            for i in ler(arq):
                partes[fatia(i["id"])].append(i)
        for nome, itens in partes.items():
            gravar(Path(destino) / f"novas_{nome}.jsonl", itens)
        print({nome: len(v) for nome, v in partes.items()})
        return
    with Executor("dados/censo.duckdb", TABELAS, timeout_s=10) as ex:
        if cmd == "validar":
            boas, descartes = validar(Path(args[0]), [Path(a) for a in args[2:]], ex)
            gravar(args[1], boas)
            print(f"{args[0]}: {len(boas)} válidas; descartes {descartes}")
        elif cmd == "concordar":
            perguntas = ler(args[0])
            boas = concordar(perguntas, ler(args[1]), ex)
            gravar(args[2], boas)
            print(f"{args[0]}: {len(boas)} de {len(perguntas)} concordam")
        else:
            sys.exit(__doc__)


if __name__ == "__main__":
    main()
