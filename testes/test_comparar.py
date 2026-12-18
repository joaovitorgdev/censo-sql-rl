import pytest

from censo_sql.comparar import mcnemar


def test_mcnemar_exato_bate_com_binomial():
    # 10 discordâncias, todas a favor de B: p = 2 * 0.5**10
    a = [False] * 10 + [True] * 5
    b = [True] * 10 + [True] * 5
    assert mcnemar(a, b) == (0, 10, pytest.approx(2 / 1024))


def test_mcnemar_empate_e_sem_discordancia():
    assert mcnemar([True, False], [False, True])[2] == 1.0
    assert mcnemar([True, True], [True, True]) == (0, 0, 1.0)
