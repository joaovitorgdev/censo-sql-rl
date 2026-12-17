from decimal import Decimal

from censo_sql.metricas import pede_ordem, resultados_iguais


def test_sem_order_by_a_ordem_das_linhas_nao_importa():
    assert resultados_iguais([(1, "a"), (2, "b")], [(2, "b"), (1, "a")], ordenado=False)


def test_com_order_by_a_ordem_importa():
    assert not resultados_iguais([(1,), (2,)], [(2,), (1,)], ordenado=True)
    assert resultados_iguais([(1,), (2,)], [(1,), (2,)], ordenado=True)


def test_duplicatas_contam():
    assert not resultados_iguais([(1,), (1,)], [(1,)], ordenado=False)


def test_ordem_das_colunas_nao_importa():
    assert resultados_iguais([(1, "a"), (2, "b")], [("a", 1), ("b", 2)], ordenado=False)


def test_numeros_de_tipos_diferentes_com_mesmo_valor_sao_iguais():
    assert resultados_iguais([(3,)], [(3.0,)], ordenado=False)
    assert resultados_iguais([(Decimal("0.3333333"),)], [(1 / 3,)], ordenado=False)


def test_numero_diferente_nao_e_igual():
    assert not resultados_iguais([(0.33,)], [(0.34,)], ordenado=False)


def test_null_so_e_igual_a_null():
    assert resultados_iguais([(None,)], [(None,)], ordenado=False)
    assert not resultados_iguais([(None,)], [(0,)], ordenado=False)
    assert not resultados_iguais([(None,)], [("",)], ordenado=False)


def test_texto_nao_vira_numero():
    assert not resultados_iguais([(1,)], [("1",)], ordenado=False)


def test_booleano_nao_e_inteiro():
    assert not resultados_iguais([(True,)], [(1,)], ordenado=False)


def test_numero_de_colunas_diferente():
    assert not resultados_iguais([(1, 2)], [(1,)], ordenado=False)


def test_vazio_igual_a_vazio():
    assert resultados_iguais([], [], ordenado=False)


def test_pede_ordem_so_com_order_by_externo():
    assert pede_ordem("SELECT a FROM t ORDER BY a")
    assert not pede_ordem("SELECT a FROM (SELECT a FROM t ORDER BY a LIMIT 3) s")
    assert not pede_ordem("SELECT COUNT(*) FROM t")


def test_contagem_grande_errada_por_uma_unidade_nao_empata():
    assert not resultados_iguais([(46018380,)], [(46018381,)], ordenado=False)
    assert resultados_iguais([(46018380,)], [(46018380.0,)], ordenado=False)
