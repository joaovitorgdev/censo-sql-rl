"""GRPO com recompensa binária de execução, no estilo DAPO (sem KL, clip-higher, perda por token).

Uso: uv run python -m censo_sql.treinar_grpo --modelo modelos/sft-1.7b --passos 300 --saida modelos/grpo-1.7b
Piloto (Codex): rode antes com --passos 20 e veja segundos por passo e memória.
"""

import argparse
import json
import os
from pathlib import Path

from .benchmark import TABELAS
from .esquema import esquema
from .executor import Executor
from .prompt import montar_prompt
from .recompensa import recompensa

_executor: Executor | None = None


def _texto(completion: object) -> str:
    """O TRL entrega a resposta como texto ou como lista de mensagens."""
    if isinstance(completion, list):
        return completion[-1]["content"]
    return str(completion)


def recompensa_execucao(prompts: list, completions: list, sql_ouro: list[str], banco: list[str], **_: object):
    global _executor
    if _executor is None:
        _executor = Executor(banco[0], TABELAS, timeout_s=3)
    return [recompensa(_texto(c), ouro, _executor) for c, ouro in zip(completions, sql_ouro, strict=True)]


def dados_grpo(caminho: Path, pular: int, banco: str) -> list[dict]:
    linhas = [json.loads(x) for x in caminho.read_text(encoding="utf-8").splitlines() if x.strip()][pular:]
    contexto = esquema(banco)
    return [
        {"prompt": [{"role": "user", "content": montar_prompt(i["pergunta"], contexto)}], "sql_ouro": i["sql"],
         "banco": banco}
        for i in linhas
    ]  # fmt: skip


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--modelo", required=True)
    args.add_argument("--treino", type=Path, default=Path("dados/treino.jsonl"))
    args.add_argument("--pular", type=int, default=2000, help="os primeiros N ficaram para o SFT")
    args.add_argument("--banco", default="dados/censo.duckdb")
    args.add_argument("--passos", type=int, default=300)
    args.add_argument("--geracoes", type=int, default=4)  # 8 respostas de ~3,5k tokens não cabem
    args.add_argument("--lr", type=float, default=1e-5)
    args.add_argument("--saida", type=Path, required=True)
    a = args.parse_args()

    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("USE_HUB_KERNELS", "NO")
    import torch

    # no Windows o cache do PyTorch que passa da VRAM vai para a RAM compartilhada e o passo fica ~4x mais lento;
    # com o teto, o alocador devolve o cache e tenta de novo antes de dar OOM (o desktop usa ~1,2 GB dos 12)
    torch.cuda.set_per_process_memory_fraction(0.85)
    # na geração do GRPO o SDPA caía no caminho "math", que monta a matriz de atenção inteira (6 GiB para
    # 8 respostas de ~3,5k tokens); sem ele, sobra o kernel de memória eficiente
    torch.backends.cuda.enable_math_sdp(False)
    from datasets import Dataset
    from peft import LoraConfig
    from trl import GRPOConfig, GRPOTrainer

    dados = Dataset.from_list(dados_grpo(a.treino, a.pular, a.banco)).shuffle(seed=0)
    config = GRPOConfig(
        output_dir=str(a.saida),
        max_steps=a.passos,
        per_device_train_batch_size=1,
        # gera 1 prompt por vez: 64 respostas de ~3,5k tokens de uma vez pediriam ~27 GB de cache KV
        steps_per_generation=a.geracoes,
        gradient_accumulation_steps=8 * a.geracoes,  # 8 prompts por passo
        num_generations=a.geracoes,
        # reusar as gerações só faria sentido depois de um passo do otimizador; aqui o reuso cairia dentro do
        # mesmo passo (razão sempre 1), então cada geração é usada uma vez e o clip-higher fica inativo
        num_iterations=1,
        max_completion_length=256,
        temperature=1.0,
        beta=0.0,  # DAPO: sem KL
        epsilon=0.2,
        epsilon_high=0.28,  # DAPO: clip-higher
        loss_type="dapo",  # perda por token
        mask_truncated_completions=True,  # DAPO: resposta cortada não ensina nada
        learning_rate=a.lr,
        lr_scheduler_type="cosine",
        warmup_steps=5,
        bf16=True,
        gradient_checkpointing=True,
        logging_steps=1,
        save_steps=25,
        report_to="none",
        model_init_kwargs={"dtype": torch.bfloat16},
        chat_template_kwargs={"enable_thinking": False},
    )
    lora = LoraConfig(r=32, lora_alpha=64, lora_dropout=0.0, target_modules="all-linear", task_type="CAUSAL_LM")
    treinador = GRPOTrainer(
        model=a.modelo, reward_funcs=recompensa_execucao, args=config, train_dataset=dados, peft_config=lora
    )
    # retoma do último checkpoint se houver: uma pausa não perde o treino
    treinador.train(resume_from_checkpoint=any(a.saida.glob("checkpoint-*")) or None)
    treinador.model.merge_and_unload().save_pretrained(a.saida)
    treinador.processing_class.save_pretrained(a.saida)
    print(f"modelo GRPO salvo em {a.saida}")


if __name__ == "__main__":
    main()
