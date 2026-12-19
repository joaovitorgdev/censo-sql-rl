<div align="center">

<img src=".github/readme/cabecalho.svg" width="880" alt="censo-sql-rl: Text-to-SQL em português com um modelo de 1,7B. Perguntas sobre o Censo Escolar 2025 viram consultas DuckDB; Qwen3-1.7B com SFT (LoRA) e GRPO numa RTX 5070 de 12 GB." />

</div>

Text-to-SQL em português sobre os microdados do **Censo Escolar 2025 (INEP)**, com um modelo pequeno (Qwen3-1.7B) treinado
numa RTX 5070 de 12 GB: SFT com LoRA e, depois, GRPO com recompensa de execução.

A pergunta é em português ("quantas escolas municipais rurais do Maranhão não têm internet?"); o modelo escreve uma consulta
DuckDB; a consulta roda num executor isolado; a resposta conta se o resultado for igual ao da consulta gabarito.

## Placar

<div align="center">

<img src=".github/readme/placar.svg" width="880" alt="Placar de acurácia de execução. Teste novo (288): sem treino 3,1%, SFT v1 6,9%, SFT v2 45,5%, SFT v2 + GRPO 44,8%. Teste das 10 categorias (235): 9,4%, 46,8%, 68,1% e 69,4%. GRPO e SFT v2 empatam (McNemar p = 0,81 e 0,51)." />

</div>

Acurácia de execução (EX), consulta gulosa, com intervalo de confiança de 95% (Wilson). Comparações pareadas com McNemar exato.

| Modelo | Teste novo (288) | Teste das 10 categorias (235) |
|---|---|---|
| Qwen3-1.7B, sem treino | 3,1% | 9,4% |
| SFT v1: só templates | 6,9% | 46,8% |
| **SFT v2: templates + perguntas novas** | **45,5%** (IC 39,8–51,3) | **68,1%** (IC 61,9–73,7) |
| SFT v2 + GRPO | 44,8% (IC 39,2–50,6) | 69,4% (IC 63,2–74,9) |

- **SFT v2 vs v1:** p < 0,0001 nos dois testes (117 × 6 e 56 × 6 perguntas que só um dos dois acerta).
- **Sem as 19 "irmãs":** o teste novo tem 19 perguntas com SQL quase igual (Jaccard ≥ 0,9) a uma do treino
  ([lista](benchmark/novas_teste_irmas.txt)). Sem elas, o SFT v2 fica em 45,4%: o ganho não vem de decorar irmãs.
- **GRPO vs SFT v2:** sem diferença. Teste novo 10 × 8 perguntas que só um acerta (p = 0,81); teste das 10 categorias
  3 × 6 (p = 0,51). Sem as irmãs, 45,4% e 45,0%.

### O que os dois testes medem

- **Teste das 10 categorias** ([benchmark/teste.jsonl](benchmark/teste.jsonl)): 235 perguntas escritas à parte por três
  agentes (Claude, Codex, Antigravity), com anotação cruzada (95% de concordância). Mas segue as mesmas 10 categorias dos
  templates de treino, então mede em boa parte o quanto o modelo aprendeu aqueles moldes.
- **Teste novo** ([benchmark/novas_teste.jsonl](benchmark/novas_teste.jsonl)): 288 perguntas fora dos templates (docentes,
  turmas, população, JOINs entre 3 ou 4 tabelas, CTEs, janelas). Mede se o modelo sai dos moldes, mas não é um teste
  de gente de verdade: as perguntas foram escritas pelos mesmos dois agentes e com os mesmos pedidos que as do SFT v2,
  sorteadas entre treino e teste. Parte do salto de 6,9% para 45,5% é o modelo aprendendo o estilo desses agentes.

O SFT v1 mostra por que os dois existem: no teste das categorias ele vai de 9,4% para 46,8%; no teste novo, de 3,1% para
6,9%. Treinado só em templates, o modelo inventa colunas parecidas com as do treino e esquece filtros que os templates não
tinham.

## Como os dados foram feitos

1. **Banco:** [etl.py](censo_sql/etl.py) monta o DuckDB com as tabelas `escola`, `matricula`, `docente`, `turma` e
   `municipio` (população do IBGE), com os nomes do INEP e o significado de cada código no comentário da coluna.
2. **Templates:** [sintetico.py](censo_sql/sintetico.py) gera pares pergunta/SQL em 10 famílias; cada SQL roda no banco e
   nada que repita o teste entra.
3. **Perguntas novas:** Codex e Antigravity escrevem perguntas e SQL fora dos templates; o *outro* agente escreve o SQL da
   mesma pergunta sem ver o primeiro, e só fica a pergunta em que os dois resultados batem
   ([curar.py](censo_sql/curar.py)). Foram 998 aprovadas de 1.748 válidas (43% a 92% de concordância por lote).
4. **Divisão** pelo hash do id, fixa: 30% teste congelado (com SHA-256), 50% SFT, 20% pool do GRPO.

## Treino

- **SFT** ([treinar_sft.py](censo_sql/treinar_sft.py)): LoRA r16 em todas as camadas lineares, 1 época, perda só na
  resposta. v2: 1.000 templates + as 498 perguntas novas do SFT, repetidas 2×. ~25 s por passo, 51 min no total.
- **GRPO** ([treinar_grpo.py](censo_sql/treinar_grpo.py)): a partir do SFT v2, no pool de 212 perguntas; 4 respostas por
  pergunta, 8 perguntas por passo, 75 passos fixados antes de olhar qualquer teste.
  - Recompensa binária de execução ([recompensa.py](censo_sql/recompensa.py)): 1 se o resultado bate com o gabarito.
    Sem bônus de formato ou de tamanho, que viram atalho.
  - Do DAPO, ficaram a perda por token, sem KL, e o descarte de respostas cortadas. O *clip-higher* fica inativo: para
    caber em 12 GB cada rodada de respostas é usada uma vez só, e a razão de probabilidades fica em 1.
  - Antes do GRPO, o SFT v2 acerta de 1 a 3 das 4 amostras em 30% do pool. Só esses grupos dão sinal. No pool de
    templates, o SFT v1 acertava 99,8%, e o GRPO não teria o que aprender.
  - Resultado: 3,4 h de treino e a recompensa no pool foi de 0,32 a 0,34; em metade dos grupos as 4 respostas tiveram a
    mesma nota. Nos testes, nada mudou. Com 212 perguntas e 4 amostras, o sinal foi pouco. O ganho deste projeto veio dos
    dados (SFT v2), não do RL.

## Segurança do executor

O SQL vem de um modelo e é tratado como não confiável:
[politica.py](censo_sql/politica.py) aceita só uma consulta de leitura sobre as tabelas permitidas, sem funções que leem
arquivos, rede ou o estado do banco; o DuckDB abre só para leitura, sem acesso externo e com a configuração travada; cada
consulta roda num processo filho que morre no timeout ([executor.py](censo_sql/executor.py)).

## Métrica

[metricas.py](censo_sql/metricas.py): as linhas são um multiconjunto (a ordem só conta se o gabarito tiver `ORDER BY`), a
ordem das colunas não importa, inteiros se comparam exatamente e os demais números com 6 algarismos significativos.
[erros.py](censo_sql/erros.py) separa os erros em consulta proibida, erro de execução, linhas demais e resultado errado.

## Reproduzir

```powershell
uv sync --group dev --group treino
uv run python -m censo_sql.etl                       # precisa dos CSVs do INEP em dados/bruto/censo_2025
uv run python -m censo_sql.sintetico --n 6000
uv run python -m censo_sql.treinar_sft --modelo modelos/Qwen3-1.7B --treino dados/sft2.jsonl --n 1996 --saida modelos/sft2-1.7b
uv run python -m censo_sql.treinar_grpo --modelo modelos/sft2-1.7b --treino dados/grpo2.jsonl --pular 0 --passos 75 --saida modelos/grpo2-1.7b
uv run python -m censo_sql.avaliar --modelo modelos/sft2-1.7b --perguntas benchmark/novas_teste.jsonl
uv run python -m censo_sql.comparar resultados/sft-1.7b_novas_teste.jsonl resultados/sft2-1.7b_novas_teste.jsonl
uv run pytest
```

No Windows, todo script que usa a GPU fixa um teto de VRAM (`set_per_process_memory_fraction`) e desliga o SDPA "math".
Sem isso, o cache transborda para a RAM compartilhada e o treino fica de 3 a 30 vezes mais lento, sem dar erro.

## Dados e licença

- Microdados do Censo Escolar 2025: INEP, dados abertos ([gov.br/inep](https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/microdados/censo-escolar)). O banco não está no repositório; [etl.py](censo_sql/etl.py) o monta a partir dos CSVs.
- [dados/novas](dados/novas): as 998 perguntas novas aprovadas, cada uma com o SQL do autor (`sql`) e o do anotador (`anotador_sql`). `python -m censo_sql.curar dividir` refaz a divisão.
- Código sob a licença MIT ([LICENSE](LICENSE)).

## Limitações

- Os gabaritos são de IA, filtrados por concordância entre duas famílias de modelo, não por um humano. Concordar não prova
  que está certo: os dois podem errar igual.
- Um só banco (Censo 2025), um só idioma e um só tamanho de modelo.
- O teste das 10 categorias, as perguntas novas e o treino foram escritos pelos mesmos três agentes, então nenhum dos dois testes mede perguntas reais. Um teste com
  perguntas reais de gestores ([benchmark/gestor](benchmark/gestor)) ainda está para ser escrito.
