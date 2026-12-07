import pytest

from biasfeed.inflation_pipeline import inflation_driver_z, regime_tag


def _t(**o):
    a = dict(ppi_yoy=3.0, cpi_yoy=3.0, core_3m_ann=3.0, core_3m_prev=3.0, mom_surprise_z=0.0,
             trimmed_mom=0.3, trimmed_mom_prev=0.3, diffusion=50.0, diffusion_prev=50.0)
    a.update(o)
    return regime_tag(**a)


def test_regime_precedence():
    assert _t() == "neutral"
    assert _t(core_3m_ann=3.5, mom_surprise_z=0.5) == "re_accelerating"
    assert _t(core_3m_ann=3.5, mom_surprise_z=0.4) == "neutral"          # needs both conditions
    assert _t(ppi_yoy=5.0) == "pass_through"
    assert _t(ppi_yoy=5.0, core_3m_ann=3.5, mom_surprise_z=1.0) == "re_accelerating"  # first match
    assert _t(trimmed_mom=0.2, diffusion=45.0) == "peaking"
    assert _t(trimmed_mom=0.2) == "neutral"                              # both must fall


def test_driver_z_values_and_clip():
    assert inflation_driver_z("re_accelerating", 1.0) == pytest.approx(2.0)
    assert inflation_driver_z("peaking", -1.0) == pytest.approx(-1.0)
    assert inflation_driver_z("neutral", 0.0) == 0.0
    assert inflation_driver_z("re_accelerating", 5.0) == 3.0
    assert inflation_driver_z("peaking", -9.0) == -3.0
