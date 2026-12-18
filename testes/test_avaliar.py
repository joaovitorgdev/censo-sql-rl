import pytest

from censo_sql.avaliar import resumo, wilson


def test_wilson_bate_com_valor_de_referencia():
    # 80 de 100: IC de Wilson 95% = [0,7112; 0,8667]
    baixo, alto = wilson(80, 100)
    assert baixo == pytest.approx(0.7112, abs=1e-4) and alto == pytest.approx(0.8667, abs=1e-4)
    assert wilson(0, 0) == (0.0, 0.0)
    assert wilson(0, 10)[0] == 0.0 and wilson(10, 10)[1] == 1.0


def test_resumo_geral_e_por_categoria():
    resultados = [
        {"categoria": "contagem", "ex": True},
        {"categoria": "contagem", "ex": False},
        {"categoria": "ranking", "ex": True},
    ]
    r = resumo(resultados)
    assert r["geral"]["n"] == 3 and r["geral"]["ex"] == pytest.approx(2 / 3)
    assert r["por_categoria"]["contagem"]["ex"] == 0.5 and r["por_categoria"]["ranking"]["n"] == 1


def test_pass_at_k_estimador_nao_enviesado():
    from censo_sql.avaliar import pass_at_k

    assert pass_at_k(8, 0, 1) == 0.0 and pass_at_k(8, 8, 4) == 1.0
    assert pass_at_k(8, 2, 1) == pytest.approx(2 / 8)
    assert pass_at_k(8, 2, 8) == 1.0
    assert pass_at_k(8, 1, 4) == pytest.approx(1 - 35 / 70)  # 1 - C(7,4)/C(8,4)


def test_tipo_do_erro_separa_as_causas():
    from censo_sql.erros import tipo_do_erro
    from censo_sql.executor import Resultado

    assert tipo_do_erro(None, None) == "sem_sql"
    assert tipo_do_erro("SELECT 1", Resultado(True, [(1,)])) == "resultado_errado"
    assert tipo_do_erro("DROP TABLE x", Resultado(False, erro="proibida: DROP")) == "proibida"
    assert tipo_do_erro("SELECT x", Resultado(False, erro="erro: BinderException: x")) == "erro_execucao"
    assert tipo_do_erro("SELECT 1", Resultado(False, erro="timeout")) == "timeout"
