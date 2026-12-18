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


def pass_at_k(n: int, c: int, k: int) -> float:
    """Estimador não enviesado de pass@k (Chen et al., 2021): n amostras, c corretas."""
    return 1.0 if n - c < k else 1.0 - math.comb(n - c, k) / math.comb(n, k)


def gerar(modelo_dir: str, prompts: list[str], lote: int, max_novos: int, pensar: bool, amostras: int = 1) -> list[str]:
    """Uma resposta gulosa por prompt, ou `amostras` respostas amostradas seguidas (para pass@k)."""
    import os

    # pesos locais; sem baixar kernels do Hub em tempo de execução (o do Qwen3.5 exigiria trust_remote_code)
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("USE_HUB_KERNELS", "NO")
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    # mesmo motivo do treino: sem teto, o cache transborda para a RAM compartilhada no Windows e a geração
    # fica dezenas de vezes mais lenta; sem o caminho "math", o SDPA não monta a matriz de atenção inteira
    torch.cuda.set_per_process_memory_fraction(0.85)
    torch.backends.cuda.enable_math_sdp(False)

    tok = AutoTokenizer.from_pretrained(modelo_dir, padding_side="left")
    modelo = AutoModelForCausalLM.from_pretrained(modelo_dir, dtype=torch.bfloat16, device_map="cuda").eval()
    textos = [
        tok.apply_chat_template(
            [{"role": "user", "content": p}], tokenize=False, add_generation_prompt=True, enable_thinking=pensar
        )
        for p in prompts
    ]
    amostragem = (
        {"do_sample": False}
        if amostras == 1
        else {"do_sample": True, "temperature": 0.7, "top_p": 0.95, "num_return_sequences": amostras}
    )
    saidas = []
    for i in range(0, len(textos), lote):
        entrada = tok(textos[i : i + lote], return_tensors="pt", padding=True).to("cuda")
        with torch.inference_mode():
            gerado = modelo.generate(**entrada, max_new_tokens=max_novos, **amostragem)
        saidas += tok.batch_decode(gerado[:, entrada["input_ids"].shape[1] :], skip_special_tokens=True)
        print(f"  {len(saidas) // amostras}/{len(textos)}", flush=True)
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
    args.add_argument("--amostras", type=int, default=1, help="k > 1: amostra k respostas e mede pass@k")
    a = args.parse_args()

    # o dev e o treino não têm dificuldade
    itens = carregar_jsonl(a.perguntas, campos=("id", "categoria", "pergunta", "sql"))
    contexto = esquema(a.banco)
    inicio = time.time()
    prompts = [montar_prompt(i["pergunta"], contexto) for i in itens]
    k = a.amostras
    saidas = gerar(a.modelo, prompts, a.lote, a.max_novos, a.pensar, k)
    segundos = time.time() - inicio
    resultados = []
    with Executor(a.banco, TABELAS, timeout_s=30) as ex:
        for j, i in enumerate(itens):
            respostas = saidas[j * k : (j + 1) * k]
            acertos = [recompensa(s, i["sql"], ex) == 1.0 for s in respostas]
            extra = {"respostas": respostas, "acertos": sum(acertos), "amostras": k} if k > 1 else {}
            resultados.append(
                {**i, "resposta": respostas[0], "sql_previsto": extrair_sql(respostas[0]), "ex": acertos[0], **extra}
            )
    nome = f"{Path(a.modelo).name}{'-pensar' if a.pensar else ''}{f'-k{k}' if k > 1 else ''}_{a.perguntas.stem}"
    a.saida.mkdir(exist_ok=True)
    (a.saida / f"{nome}.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in resultados), encoding="utf-8"
    )
    final = {"modelo": nome, "segundos": round(segundos), **resumo(resultados)}
    if k > 1:  # com amostragem, o EX acima é o da 1ª amostra; o pass@k usa todas
        final["pass@k"] = {
            str(m): sum(pass_at_k(k, r["acertos"], m) for r in resultados) / len(resultados)
            for m in (1, 2, 4, 8, 16)
            if m <= k
        }
        print("pass@k:", {m: f"{v:.1%}" for m, v in final["pass@k"].items()})
    (a.saida / f"{nome}.json").write_text(json.dumps(final, ensure_ascii=False, indent=2), encoding="utf-8")
    g = final["geral"]
    print(f"{nome}: EX = {g['ex']:.1%} (IC95 {g['ic95'][0]:.1%}-{g['ic95'][1]:.1%}, n={g['n']}) em {segundos:.0f}s")


if __name__ == "__main__":
    main()
