"""Instrument registry + ticker search. Natively covered: ES, NQ, RTY, GC. Everything else resolves honestly:
derived (same underlying / tracks / inverse / leveraged), indicative (correlated proxy, not calibrated for it), or not covered."""
from __future__ import annotations

import re
from dataclasses import dataclass

COVERED = ("ES", "NQ", "RTY", "GC")
REL_TEXT = {
    "same": "same underlying as {p}",
    "tracks": "ETF that tracks the same market as {p}",
    "inverse": "inverse of {p}: a bearish {p} call implies a bullish tilt here, and vice versa",
    "leveraged": "leveraged exposure to {p}: same direction, larger moves",
    "correlated": "correlated with {p}; indicative only, not calibrated for this instrument",
}
STATUS = {"same": "derived", "tracks": "derived", "inverse": "derived", "leveraged": "derived", "correlated": "indicative"}


@dataclass(frozen=True)
class Instrument:
    symbol: str
    name: str
    cls: str
    proxy: str | None = None
    relation: str | None = None
    aliases: tuple[str, ...] = ()


def _i(symbol, name, cls, proxy=None, relation=None, *aliases):
    return Instrument(symbol, name, cls, proxy, relation, tuple(a.lower() for a in aliases))


REGISTRY: tuple[Instrument, ...] = (
    _i("ES", "E-mini S&P 500 futures", "equity index future", "ES", "same", "sp500", "s&p", "spx futures"),
    _i("NQ", "E-mini Nasdaq-100 futures", "equity index future", "NQ", "same", "nasdaq", "ndx futures"),
    _i("RTY", "E-mini Russell 2000 futures", "equity index future", "RTY", "same", "russell", "small caps"),
    _i("GC", "COMEX Gold futures", "commodity future", "GC", "same", "gold", "comex gold"),
    _i("MES", "Micro E-mini S&P 500", "equity index future", "ES", "same"),
    _i("MNQ", "Micro E-mini Nasdaq-100", "equity index future", "NQ", "same"),
    _i("M2K", "Micro E-mini Russell 2000", "equity index future", "RTY", "same"),
    _i("MGC", "Micro Gold futures", "commodity future", "GC", "same"),
    _i("SPX", "S&P 500 index", "index", "ES", "same", "sp500 index"),
    _i("XSP", "Mini-SPX index", "index", "ES", "same"),
    _i("SPY", "SPDR S&P 500 ETF", "etf", "ES", "tracks"),
    _i("IVV", "iShares Core S&P 500 ETF", "etf", "ES", "tracks"),
    _i("VOO", "Vanguard S&P 500 ETF", "etf", "ES", "tracks"),
    _i("SPXL", "Direxion Daily S&P 500 Bull 3X", "etf", "ES", "leveraged"),
    _i("UPRO", "ProShares UltraPro S&P 500 (3x)", "etf", "ES", "leveraged"),
    _i("SPXS", "Direxion Daily S&P 500 Bear 3X", "etf", "ES", "inverse"),
    _i("SPXU", "ProShares UltraPro Short S&P 500", "etf", "ES", "inverse"),
    _i("NDX", "Nasdaq-100 index", "index", "NQ", "same", "nasdaq 100"),
    _i("QQQ", "Invesco QQQ Trust", "etf", "NQ", "tracks", "qqqs"),
    _i("TQQQ", "ProShares UltraPro QQQ (3x)", "etf", "NQ", "leveraged"),
    _i("SQQQ", "ProShares UltraPro Short QQQ (-3x)", "etf", "NQ", "inverse"),
    _i("RUT", "Russell 2000 index", "index", "RTY", "same"),
    _i("IWM", "iShares Russell 2000 ETF", "etf", "RTY", "tracks"),
    _i("TNA", "Direxion Daily Small Cap Bull 3X", "etf", "RTY", "leveraged"),
    _i("TZA", "Direxion Daily Small Cap Bear 3X", "etf", "RTY", "inverse"),
    _i("GLD", "SPDR Gold Shares", "etf", "GC", "tracks", "gold etf"),
    _i("IAU", "iShares Gold Trust", "etf", "GC", "tracks"),
    _i("OG", "Options on COMEX Gold futures", "option", "GC", "same", "gold options"),
    _i("XAUUSD", "Gold spot (USD)", "spot", "GC", "same", "gold spot"),
    _i("GDX", "VanEck Gold Miners ETF", "etf", "GC", "correlated", "gold miners"),
    _i("YM", "E-mini Dow futures", "equity index future", "ES", "correlated", "dow"),
    _i("DIA", "SPDR Dow Jones ETF", "etf", "ES", "correlated", "dow etf"),
    _i("XLK", "Technology Select Sector SPDR", "etf", "NQ", "correlated", "tech sector"),
    _i("SMH", "VanEck Semiconductor ETF", "etf", "NQ", "correlated", "semiconductors", "chips"),
    _i("AAPL", "Apple Inc.", "stock", "NQ", "correlated", "apple"),
    _i("MSFT", "Microsoft Corp.", "stock", "NQ", "correlated", "microsoft"),
    _i("NVDA", "NVIDIA Corp.", "stock", "NQ", "correlated", "nvidia"),
    _i("AMZN", "Amazon.com Inc.", "stock", "NQ", "correlated", "amazon"),
    _i("GOOGL", "Alphabet Inc.", "stock", "NQ", "correlated", "google", "alphabet"),
    _i("META", "Meta Platforms Inc.", "stock", "NQ", "correlated", "facebook"),
    _i("TSLA", "Tesla Inc.", "stock", "NQ", "correlated", "tesla"),
    _i("KRE", "SPDR S&P Regional Banking ETF", "etf", "RTY", "correlated", "regional banks"),
    _i("XLF", "Financial Select Sector SPDR", "etf", "ES", "correlated", "financials"),
    _i("XLE", "Energy Select Sector SPDR", "etf", "ES", "correlated", "energy sector"),
    _i("SLV", "iShares Silver Trust", "etf", "GC", "correlated", "silver etf"),
    _i("SI", "COMEX Silver futures", "commodity future", "GC", "correlated", "silver"),
    _i("HG", "COMEX Copper futures", "commodity future", None, None, "copper"),
    _i("CL", "WTI Crude Oil futures", "commodity future", None, None, "crude", "oil", "wti"),
    _i("NG", "Henry Hub Natural Gas futures", "commodity future", None, None, "natgas", "natural gas"),
    _i("ZN", "10-Year T-Note futures", "rates future", None, None, "10 year", "treasury"),
    _i("ZB", "U.S. Treasury Bond futures", "rates future", None, None, "30 year", "long bond"),
    _i("ZT", "2-Year T-Note futures", "rates future", None, None, "2 year"),
    _i("6E", "Euro FX futures", "fx future", None, None, "euro", "eurusd"),
    _i("6J", "Japanese Yen futures", "fx future", None, None, "yen", "usdjpy"),
    _i("DX", "U.S. Dollar Index futures", "fx future", None, None, "dollar", "dxy"),
    _i("VX", "VIX futures", "volatility future", None, None, "vix", "volatility"),
    _i("BTC", "Bitcoin", "crypto", None, None, "bitcoin"),
    _i("ETH", "Ether", "crypto", None, None, "ethereum"),
    _i("TLT", "iShares 20+ Year Treasury ETF", "etf", None, None, "long treasuries"),
    _i("HYG", "iShares High Yield Corporate Bond ETF", "etf", None, None, "high yield"),
)
_BY_SYMBOL = {i.symbol: i for i in REGISTRY}


def _score(i: Instrument, q: str) -> int:
    s, n = i.symbol.lower(), i.name.lower()
    if s == q:
        return 100
    if s.startswith(q):
        return 80 - len(s) + len(q)
    if q in i.aliases:
        return 75
    if any(a.startswith(q) for a in i.aliases):
        return 65
    if any(t.startswith(q) for t in re.split(r"[^a-z0-9&]+", n)):
        return 55
    if len(q) >= 3 and (q in n or any(q in a for a in i.aliases)):
        return 40
    return 0


def search(query: str, limit: int = 8) -> list[dict]:
    q = re.sub(r"\s+", " ", query.strip().lower())
    if not q:
        return []
    ranked = sorted(((_score(i, q), i) for i in REGISTRY), key=lambda t: (-t[0], t[1].symbol))
    return [resolve(i.symbol) for sc, i in ranked if sc > 0][:limit]


def resolve(symbol: str) -> dict:
    i = _BY_SYMBOL.get(symbol.upper())
    if i is None:
        return {"symbol": symbol.upper(), "name": None, "class": None, "status": "not_covered", "target": None, "relation": None,
                "note": "Unknown ticker. Coverage can be requested."}
    if i.proxy is None:
        return {"symbol": i.symbol, "name": i.name, "class": i.cls, "status": "not_covered", "target": None, "relation": None,
                "note": "Not covered yet. Coverage can be requested; the engine currently publishes ES, NQ, RTY and GC."}
    status = "covered" if i.symbol in COVERED else STATUS[i.relation]
    return {"symbol": i.symbol, "name": i.name, "class": i.cls, "status": status, "target": i.proxy, "relation": i.relation,
            "note": REL_TEXT[i.relation].format(p=i.proxy)}


def proxy_bias(bias: str, relation: str | None) -> str:
    """Directional tilt for a derived instrument. Inverse products flip the call; neutral stays neutral."""
    if relation == "inverse":
        return {"bullish": "bearish", "bearish": "bullish"}.get(bias, bias)
    return bias


def payload_registry() -> list[list]:
    return [[i.symbol, i.name, i.cls, i.proxy, i.relation, list(i.aliases)] for i in REGISTRY]
