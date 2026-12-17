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
