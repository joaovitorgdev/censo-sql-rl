"""Avalia um modelo local no benchmark: gera o SQL de cada pergunta e mede a acurácia de execução (EX).

Uso: uv run python -m censo_sql.avaliar --modelo modelos/Qwen3-1.7B --perguntas benchmark/teste.jsonl
"""

import argparse
import json
import math
import time
from collections import defaultdict
from pathlib import Path

from .benchmark import TABELAS, carregar_jsonl
from .esquema import esquema
from .executor import Executor
from .prompt import montar_prompt
from .recompensa import extrair_sql, recompensa

Z95 = 1.96


def wilson(acertos: int, total: int) -> tuple[float, float]:
    """Intervalo de confiança de 95% de Wilson para uma proporção."""
    if total == 0:
        return (0.0, 0.0)
    p = acertos / total
    centro = (p + Z95**2 / (2 * total)) / (1 + Z95**2 / total)
    margem = Z95 * math.sqrt(p * (1 - p) / total + Z95**2 / (4 * total**2)) / (1 + Z95**2 / total)
    return (max(0.0, centro - margem), min(1.0, centro + margem))


def resumo(resultados: list[dict]) -> dict:
    """EX geral e por categoria, com IC 95%."""

    def bloco(itens: list[dict]) -> dict:
        acertos = sum(int(r["ex"]) for r in itens)
        baixo, alto = wilson(acertos, len(itens))
        return {"n": len(itens), "ex": acertos / len(itens) if itens else 0.0, "ic95": [baixo, alto]}

    grupos = defaultdict(list)
    for r in resultados:
        grupos[r["categoria"]].append(r)
    return {"geral": bloco(resultados), "por_categoria": {c: bloco(v) for c, v in sorted(grupos.items())}}


def gerar(modelo_dir: str, prompts: list[str], lote: int, max_novos: int, pensar: bool) -> list[str]:
    import os

    # pesos locais; sem baixar kernels do Hub em tempo de execução (o do Qwen3.5 exigiria trust_remote_code)
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("USE_HUB_KERNELS", "NO")
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(modelo_dir, padding_side="left")
    modelo = AutoModelForCausalLM.from_pretrained(modelo_dir, dtype=torch.bfloat16, device_map="cuda").eval()
    textos = [
        tok.apply_chat_template(
            [{"role": "user", "content": p}], tokenize=False, add_generation_prompt=True, enable_thinking=pensar
        )
        for p in prompts
    ]
    saidas = []
    for i in range(0, len(textos), lote):
        entrada = tok(textos[i : i + lote], return_tensors="pt", padding=True).to("cuda")
        with torch.inference_mode():
            gerado = modelo.generate(**entrada, max_new_tokens=max_novos, do_sample=False)
        saidas += tok.batch_decode(gerado[:, entrada["input_ids"].shape[1] :], skip_special_tokens=True)
        print(f"  {len(saidas)}/{len(textos)}", flush=True)
    return saidas


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--modelo", required=True)
    args.add_argument("--perguntas", type=Path, required=True)
    args.add_argument("--banco", default="dados/censo.duckdb")
    args.add_argument("--lote", type=int, default=8)
    args.add_argument("--max-novos", type=int, default=512)
    args.add_argument("--pensar", action="store_true", help="liga o modo de raciocínio do Qwen")
    args.add_argument("--saida", type=Path, default=Path("resultados"))
    a = args.parse_args()

    itens = carregar_jsonl(a.perguntas)
    contexto = esquema(a.banco)
    inicio = time.time()
    saidas = gerar(a.modelo, [montar_prompt(i["pergunta"], contexto) for i in itens], a.lote, a.max_novos, a.pensar)
    segundos = time.time() - inicio
    with Executor(a.banco, TABELAS, timeout_s=30) as ex:
        resultados = [
            {**i, "resposta": s, "sql_previsto": extrair_sql(s), "ex": recompensa(s, i["sql"], ex) == 1.0}
            for i, s in zip(itens, saidas, strict=True)
        ]
    nome = f"{Path(a.modelo).name}{'-pensar' if a.pensar else ''}_{a.perguntas.stem}"
    a.saida.mkdir(exist_ok=True)
    (a.saida / f"{nome}.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in resultados), encoding="utf-8"
    )
    final = {"modelo": nome, "segundos": round(segundos), **resumo(resultados)}
    (a.saida / f"{nome}.json").write_text(json.dumps(final, ensure_ascii=False, indent=2), encoding="utf-8")
    g = final["geral"]
    print(f"{nome}: EX = {g['ex']:.1%} (IC95 {g['ic95'][0]:.1%}-{g['ic95'][1]:.1%}, n={g['n']}) em {segundos:.0f}s")


if __name__ == "__main__":
    main()
