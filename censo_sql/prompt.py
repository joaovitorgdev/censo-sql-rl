"""Prompt do modelo: esquema + convenções + pergunta. As mesmas convenções valem para quem escreve o gabarito."""

CONVENCOES = """\
Convenções (Censo Escolar 2025, DuckDB):
- "Escola" sem outra qualificação significa escola em atividade (tp_situacao_funcionamento = 1).
- Rede pública = tp_dependencia IN (1, 2, 3); rede privada = tp_dependencia = 4.
- Percentual vai de 0 a 100. Não arredonde nada, a não ser que a pergunta peça.
- Devolva só as colunas pedidas, na ordem em que aparecem na pergunta. Em rankings, devolva o nome e o valor.
- Identifique a UF pela sigla (sg_uf) e a região e o município pelo nome, salvo se a pergunta pedir outra coisa.
- Use ORDER BY só quando a pergunta pedir ordem ou ranking.
- Contagens nulas (NULL) ficam de fora das somas e médias, como o SQL já faz."""

INSTRUCAO = "Escreva uma única consulta SQL (DuckDB) que responda à pergunta. Responda só com o SQL num bloco ```sql."


def montar_prompt(pergunta: str, esquema: str) -> str:
    return f"{esquema}\n\n{CONVENCOES}\n\n{INSTRUCAO}\n\nPergunta: {pergunta}"
