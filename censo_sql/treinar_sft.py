"""SFT com LoRA nos pares sintéticos: ensina o formato e as convenções antes do GRPO.

Uso: uv run python -m censo_sql.treinar_sft --modelo modelos/Qwen3-1.7B --n 2000 --saida modelos/sft-1.7b
A perda conta só a resposta (prompt/completion), não o esquema repetido no prompt.
"""

import argparse
import json
import os
from pathlib import Path

from .esquema import esquema
from .prompt import montar_prompt


def exemplos(caminho: Path, n: int, contexto: str) -> list[dict]:
    linhas = [x for x in caminho.read_text(encoding="utf-8").splitlines() if x.strip()][:n]
    return [
        {
            "prompt": [{"role": "user", "content": montar_prompt(i["pergunta"], contexto)}],
            "completion": [{"role": "assistant", "content": f"```sql\n{i['sql']}\n```"}],
        }
        for i in map(json.loads, linhas)
    ]


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--modelo", required=True)
    args.add_argument("--treino", type=Path, default=Path("dados/treino.jsonl"))
    args.add_argument("--n", type=int, default=2000)
    args.add_argument("--banco", default="dados/censo.duckdb")
    args.add_argument("--saida", type=Path, required=True)
    args.add_argument("--lr", type=float, default=1e-4)
    args.add_argument("--rank", type=int, default=16)
    a = args.parse_args()

    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("USE_HUB_KERNELS", "NO")
    import torch

    # no Windows o cache do PyTorch que passa da VRAM vai para a RAM compartilhada e o passo fica ~4x mais lento;
    # com o teto, o alocador devolve o cache e tenta de novo antes de dar OOM (pico real do SFT: 7,4 GiB)
    torch.cuda.set_per_process_memory_fraction(0.85)
    torch.backends.cuda.enable_math_sdp(False)  # o caminho "math" monta a matriz de atenção inteira
    from datasets import Dataset
    from peft import LoraConfig
    from trl import SFTConfig, SFTTrainer

    dados = Dataset.from_list(exemplos(a.treino, a.n, esquema(a.banco)))
    config = SFTConfig(
        output_dir=str(a.saida),
        num_train_epochs=1,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=16,
        learning_rate=a.lr,
        lr_scheduler_type="cosine",
        warmup_steps=5,
        bf16=True,
        gradient_checkpointing=True,
        max_length=4608,
        completion_only_loss=True,
        logging_steps=5,
        save_strategy="steps",
        save_steps=20,
        save_total_limit=2,
        report_to="none",
        model_init_kwargs={"dtype": torch.bfloat16},
    )
    lora = LoraConfig(
        r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05, target_modules="all-linear", task_type="CAUSAL_LM"
    )
    treinador = SFTTrainer(model=a.modelo, args=config, train_dataset=dados, peft_config=lora)
    # retoma do último checkpoint se houver: uma pausa não perde o treino
    treinador.train(resume_from_checkpoint=any(a.saida.glob("checkpoint-*")) or None)
    fundido = treinador.model.merge_and_unload()
    fundido.save_pretrained(a.saida)
    treinador.processing_class.save_pretrained(a.saida)
    print(f"modelo SFT salvo em {a.saida}")


if __name__ == "__main__":
    main()
