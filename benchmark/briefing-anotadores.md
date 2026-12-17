# Anotação independente: escrever o SQL de perguntas já prontas

Você recebe perguntas em português sobre o Censo Escolar 2025 (DuckDB), cada uma com um `id`. Escreva, para cada uma, **uma** consulta SQL DuckDB que responda exatamente o que foi perguntado.

- O esquema e as convenções estão em `benchmark/esquema.txt`. As convenções são obrigatórias:
  - "escola" sem qualificação significa em atividade;
  - não arredonde;
  - devolva só as colunas pedidas, na ordem pedida;
  - use ORDER BY só quando a pergunta pedir ordem ou ranking.
- Use só as tabelas e colunas do esquema. Escreva o SQL numa única linha, sem `;`.
- Se a pergunta tiver mais de uma leitura razoável, escolha a mais literal.

Saída: JSONL, uma linha por pergunta e na mesma ordem, sem nenhum outro texto:
{"id": "C-001", "sql": "SELECT ..."}
