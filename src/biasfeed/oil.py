"""T7 oil: Hormuz-implied flow, supply deficit, fitted supply->price relation and risk premium."""
from __future__ import annotations


def hormuz_implied_flow(loadings_mbd: float, fujairah_oman_mbd: float) -> float:
    """Strait flow implied by loadings minus the volume bypassing via Fujairah/Oman (mb/d)."""
    return loadings_mbd - fujairah_oman_mbd


def supply_deficit(flow_mbd: float, normal_mbd: float = 20.0) -> float:
    """Shortfall versus normal throughput; never negative (a surplus is not a deficit)."""
    return max(0.0, normal_mbd - flow_mbd)


def fit_supply_price(deficits: list[float], prices: list[float]) -> tuple[float, float]:
    """OLS price = a + b * deficit. Exact on exactly linear data."""
    n = len(deficits)
    if n != len(prices) or n < 3:
        raise ValueError("need at least 3 aligned observations")
    mx, my = sum(deficits) / n, sum(prices) / n
    sxx = sum((x - mx) ** 2 for x in deficits)
    if sxx == 0:
        raise ValueError("deficit has no variation")
    b = sum((x - mx) * (y - my) for x, y in zip(deficits, prices)) / sxx
    return my - b * mx, b


def risk_premium(price: float, deficit: float, a: float, b: float) -> float:
    """Observed price minus the price the physical deficit alone would justify."""
    return price - (a + b * deficit)


def compression_score(supply_chg_mbd: float, freight_chg_pct: float, backwardation_chg: float) -> int:
    """0-3: supply recovering (>0.2 mb/d), freight easing (< -2%), backwardation narrowing (<0)."""
    return int(supply_chg_mbd > 0.2) + int(freight_chg_pct < -2.0) + int(backwardation_chg < 0)


def is_compressing(score: int) -> bool:
    return score >= 2


def oil_driver_z(premium: float, compression: int, scale: float = 10.0) -> float:
    """Premium in $/bbl over `scale`, shrunk by 25% per compression signal; + = oil supply-adverse."""
    return max(-3.0, min(3.0, premium / scale * (1.0 - 0.25 * compression)))
