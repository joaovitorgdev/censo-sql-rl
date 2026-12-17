from censo_sql import treinar_grpo
from censo_sql.treinar_grpo import recompensa_execucao

BANCO = "testes/dados/amostra_rr_ap.duckdb"


def test_recompensa_aceita_texto_e_mensagens_e_e_binaria():
    ouro = "SELECT count(*) FROM escola WHERE sg_uf = 'RR'"
    certa = "```sql\nSELECT count(*) FROM escola WHERE sg_uf = 'RR'\n```"
    try:
        notas = recompensa_execucao(
            prompts=[None] * 3,
            completions=[certa, [{"role": "assistant", "content": certa}], "DROP TABLE escola"],
            sql_ouro=[ouro] * 3,
            banco=[BANCO] * 3,
        )
    finally:
        if treinar_grpo._executor is not None:
            treinar_grpo._executor.fechar()
            treinar_grpo._executor = None
    assert notas == [1.0, 1.0, 0.0]
