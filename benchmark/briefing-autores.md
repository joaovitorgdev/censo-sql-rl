# Escrever perguntas para o benchmark de teste do censo-sql-rl

Você é um dos três autores independentes do conjunto de **teste** de um benchmark Text-to-SQL em português sobre o Censo Escolar 2025 (INEP), num banco DuckDB.

O esquema e as convenções estão em `benchmark/esquema.txt`. Leia o arquivo inteiro antes de começar. As convenções são obrigatórias: o modelo avaliado recebe exatamente esse texto.

## Tarefa

Escreva **80 perguntas**, cada uma com o SQL ouro, em **8 perguntas por categoria**:

| categoria | o que cobre |
|---|---|
| `contagem` | contar escolas ou somar matrículas com 1 a 3 filtros (UF, rede, localização, situação) |
| `infraestrutura` | filtros sobre os indicadores in_* combinados com AND, OR e NOT |
| `percentual` | proporção de escolas com uma característica, geral ou dentro de um recorte |
| `agrupamento` | um valor por grupo (UF, região, rede, localização), sem ranking |
| `ranking` | top N de municípios, UFs ou escolas por alguma medida |
| `razao` | razão entre medidas: alunos por turma, alunos por docente, alunos por sala |
| `populacao` | junção com município: matrículas por mil habitantes, escolas por 100 mil habitantes |
| `comparacao` | diferença ou razão entre dois grupos (rural × urbana, estadual × municipal) |
| `subconsulta` | HAVING, acima ou abaixo da média, municípios em que todas ou nenhuma escola tem algo |
| `etapas` | etapas e modalidades: creche, pré-escola, anos iniciais e finais, médio, EJA, profissional, educação especial, cor/raça, sexo, tempo integral, noturno |

## Regras de qualidade

1. **Português natural**, como um gestor de secretaria de educação perguntaria. Nunca use o nome de uma coluna na pergunta: escreva "escolas com biblioteca", não "in_biblioteca". Varie a forma de perguntar.
2. **Uma única interpretação.** Se dá para entender de dois jeitos, deixe explícito: "em atividade", "da rede municipal", "somando todas as etapas".
3. **Resultado determinístico:**
   - nada de LIMIT com empate na fronteira;
   - em rankings, confira que o N-ésimo e o (N+1)-ésimo valores são diferentes;
   - para ordenar nomes repetidos, desempate pelo código.
4. **Resultado pequeno:** de 1 a 30 linhas. Nada de listar centenas de escolas.
5. **Cubra todas as tabelas:** escola, matricula, docente, turma e municipio. Varie as UFs e as regiões, não use só SP e MG.
6. **Dificuldade variada:** cerca de 30% fáceis, 40% médias e 30% difíceis (junção de 3 tabelas, CTE, subconsulta correlacionada ou percentual dentro de grupo).
7. O SQL tem de ser **DuckDB válido** e usar só as tabelas do esquema. Sem funções de arquivo e sem comandos de escrita.
8. Siga as convenções à risca. "Escola" sem qualificação significa em atividade. Não arredonde. Devolva só as colunas pedidas, na ordem pedida.

## Formato de saída

JSONL, uma pergunta por linha, sem nenhum texto fora do JSONL:

```
{"id": "<PREFIXO>-001", "categoria": "contagem", "dificuldade": "facil", "pergunta": "Quantas escolas rurais da rede municipal estão em atividade no Piauí?", "sql": "SELECT count(*) FROM escola WHERE tp_localizacao = 2 AND tp_dependencia = 3 AND tp_situacao_funcionamento = 1 AND sg_uf = 'PI'"}
```

`dificuldade` ∈ {facil, media, dificil}. O SQL fica numa única linha, sem `;` no final.
