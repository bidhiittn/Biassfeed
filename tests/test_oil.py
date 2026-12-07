import pytest

from biasfeed import oil as O


def test_flow_and_deficit():
    f = O.hormuz_implied_flow(17.5, 1.5)
    assert f == 16.0 and O.supply_deficit(f) == 4.0
    assert O.supply_deficit(21.0) == 0.0


def test_ols_exact_on_linear_data():
    d = [0.0, 1.0, 2.0, 3.0, 5.0]
    p = [60 + 4.0 * x for x in d]
    a, b = O.fit_supply_price(d, p)
    assert a == pytest.approx(60.0) and b == pytest.approx(4.0)
    assert O.risk_premium(80.0, 3.0, a, b) == pytest.approx(8.0)
    assert O.risk_premium(72.0, 3.0, a, b) == pytest.approx(0.0)


def test_ols_guards():
    with pytest.raises(ValueError):
        O.fit_supply_price([1, 1, 1], [1, 2, 3])
    with pytest.raises(ValueError):
        O.fit_supply_price([1, 2], [1, 2])


def test_compression():
    assert O.compression_score(0.3, -3.0, -0.1) == 3
    assert O.compression_score(0.2, -2.0, 0.0) == 0  # strict inequalities
    assert O.is_compressing(2) and not O.is_compressing(1)


def test_driver_z_shrinks_with_compression_and_clips():
    assert O.oil_driver_z(10.0, 0) == pytest.approx(1.0)
    assert O.oil_driver_z(10.0, 2) == pytest.approx(0.5)
    assert O.oil_driver_z(-10.0, 0) == pytest.approx(-1.0)
    assert O.oil_driver_z(500.0, 0) == 3.0
