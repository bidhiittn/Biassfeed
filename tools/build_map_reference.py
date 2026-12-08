"""Generates config/map/* reference files (dev-only; needs `pip install pycountry`).

EVERYTHING numeric here is an analyst prior labeled `prior_v0`: exposures, transmission signs, graph
weights. None of it is measured data. Replace with sourced data (BIS, UN Comtrade, company filings)
via the ingestion providers before relying on any country ranking.
Run: python tools/build_map_reference.py
"""
from __future__ import annotations

import json
from pathlib import Path

import yaml

OUT = Path(__file__).resolve().parents[1] / "config" / "map"
OUT.mkdir(parents=True, exist_ok=True)
LABEL = "prior_v0"

# ---------------------------------------------------------------- universe
# (ticker, name, market, asset_class, tags, {iso3: weight}); ordered most-liquid-first within market.
US = {"USA": 1.0}
STOCKS = [
    ("NVDA", "NVIDIA", "stock", "equity", ["semis", "mega_cap"], {"USA": .35, "TWN": .15, "CHN": .13, "SGP": .15, "DEU": .06, "KOR": .06, "JPN": .05, "GBR": .05}),
    ("TSLA", "Tesla", "stock", "equity", ["autos", "mega_cap"], {"USA": .46, "CHN": .22, "DEU": .1, "NOR": .04, "CAN": .05, "KOR": .04, "GBR": .05, "FRA": .04}),
    ("AAPL", "Apple", "stock", "equity", ["hardware", "mega_cap"], {"USA": .42, "CHN": .19, "IRL": .08, "JPN": .07, "GBR": .06, "DEU": .06, "IND": .06, "KOR": .06}),
    ("MSFT", "Microsoft", "stock", "equity", ["software", "mega_cap"], {"USA": .50, "GBR": .08, "DEU": .06, "JPN": .06, "CHN": .05, "CAN": .05, "FRA": .05, "IND": .05, "AUS": .05, "IRL": .05}),
    ("AMZN", "Amazon", "stock", "equity", ["consumer", "mega_cap"], {"USA": .68, "DEU": .1, "GBR": .08, "JPN": .06, "IND": .04, "CAN": .04}),
    ("META", "Meta Platforms", "stock", "equity", ["internet", "mega_cap"], {"USA": .44, "IRL": .2, "GBR": .08, "DEU": .06, "IND": .08, "BRA": .07, "IDN": .07}),
    ("GOOGL", "Alphabet", "stock", "equity", ["internet", "mega_cap"], {"USA": .47, "GBR": .09, "JPN": .06, "DEU": .06, "FRA": .05, "CAN": .05, "IND": .05, "AUS": .05, "BRA": .06, "KOR": .06}),
    ("AMD", "Advanced Micro Devices", "stock", "equity", ["semis"], {"USA": .35, "CHN": .22, "TWN": .13, "SGP": .1, "JPN": .1, "DEU": .1}),
    ("AVGO", "Broadcom", "stock", "equity", ["semis", "mega_cap"], {"USA": .3, "SGP": .25, "CHN": .15, "TWN": .1, "KOR": .1, "IND": .1}),
    ("TSM", "Taiwan Semiconductor", "stock", "equity", ["semis", "foundry"], {"TWN": .45, "USA": .35, "CHN": .1, "JPN": .05, "KOR": .05}),
    ("PLTR", "Palantir", "stock", "equity", ["software"], {"USA": .65, "GBR": .15, "DEU": .1, "FRA": .1}),
    ("JPM", "JPMorgan Chase", "stock", "equity", ["banks"], {"USA": .78, "GBR": .08, "DEU": .04, "HKG": .04, "JPN": .03, "IND": .03}),
    ("BAC", "Bank of America", "stock", "equity", ["banks"], {"USA": .88, "GBR": .05, "DEU": .03, "HKG": .02, "JPN": .02}),
    ("NFLX", "Netflix", "stock", "equity", ["media"], {"USA": .42, "GBR": .1, "DEU": .06, "BRA": .06, "JPN": .05, "FRA": .05, "KOR": .05, "CAN": .05, "MEX": .05, "AUS": .06, "IND": .05}),
    ("XOM", "Exxon Mobil", "stock", "equity", ["energy", "oil_major"], {"USA": .5, "GUY": .1, "CAN": .08, "GBR": .05, "QAT": .07, "NGA": .05, "SGP": .05, "SAU": .05, "ARE": .05}),
    ("CVX", "Chevron", "stock", "equity", ["energy", "oil_major"], {"USA": .55, "KAZ": .1, "AUS": .08, "ISR": .05, "SGP": .07, "THA": .05, "NGA": .05, "CHN": .05}),
    ("WMT", "Walmart", "stock", "equity", ["retail"], {"USA": .85, "MEX": .07, "CAN": .04, "CHN": .04}),
    ("COST", "Costco", "stock", "equity", ["retail"], {"USA": .73, "CAN": .14, "MEX": .03, "JPN": .03, "KOR": .03, "GBR": .04}),
    ("LLY", "Eli Lilly", "stock", "equity", ["pharma"], {"USA": .58, "DEU": .06, "JPN": .08, "CHN": .06, "FRA": .05, "GBR": .05, "CAN": .04, "IND": .04, "BRA": .04}),
    ("UNH", "UnitedHealth", "stock", "equity", ["health"], {"USA": .92, "BRA": .04, "CHL": .02, "COL": .02}),
    ("V", "Visa", "stock", "equity", ["payments"], {"USA": .5, "GBR": .08, "BRA": .06, "DEU": .06, "JPN": .06, "IND": .06, "CAN": .06, "MEX": .06, "AUS": .06}),
    ("MA", "Mastercard", "stock", "equity", ["payments"], {"USA": .4, "GBR": .1, "DEU": .08, "BRA": .08, "IND": .08, "JPN": .07, "CAN": .06, "AUS": .06, "MEX": .07}),
    ("ORCL", "Oracle", "stock", "equity", ["software"], {"USA": .6, "GBR": .08, "DEU": .06, "JPN": .06, "FRA": .05, "IND": .05, "CAN": .05, "AUS": .05}),
    ("BRK.B", "Berkshire Hathaway", "stock", "equity", ["conglomerate", "mega_cap"], {"USA": .85, "GBR": .05, "JPN": .05, "CAN": .05}),
    ("KO", "Coca-Cola", "stock", "equity", ["staples"], {"USA": .38, "MEX": .1, "BRA": .08, "CHN": .06, "JPN": .08, "DEU": .06, "GBR": .06, "IND": .06, "NGA": .06, "ZAF": .06}),
    ("PEP", "PepsiCo", "stock", "equity", ["staples"], {"USA": .58, "MEX": .1, "GBR": .06, "CAN": .06, "RUS": .04, "BRA": .06, "CHN": .05, "SAU": .05}),
    ("ASML", "ASML", "stock", "equity", ["semis_equipment"], {"NLD": .15, "TWN": .3, "KOR": .2, "CHN": .2, "USA": .15}),
    ("NVO", "Novo Nordisk", "stock", "equity", ["pharma"], {"USA": .55, "DNK": .05, "DEU": .06, "GBR": .05, "CHN": .06, "JPN": .05, "FRA": .06, "BRA": .06, "IND": .06}),
    ("TM", "Toyota Motor", "stock", "equity", ["autos"], {"JPN": .22, "USA": .35, "CHN": .1, "THA": .08, "DEU": .06, "GBR": .05, "AUS": .07, "IDN": .07}),
    ("BABA", "Alibaba", "stock", "equity", ["internet"], {"CHN": .85, "HKG": .05, "SGP": .05, "IND": .05}),
    ("SHEL", "Shell", "stock", "equity", ["energy", "oil_major"], {"GBR": .2, "NLD": .1, "USA": .25, "QAT": .1, "NGA": .08, "AUS": .1, "BRA": .08, "MYS": .09}),
    ("BHP", "BHP Group", "stock", "equity", ["mining"], {"AUS": .4, "CHN": .4, "CHL": .1, "JPN": .05, "IND": .05}),
    ("RIO", "Rio Tinto", "stock", "equity", ["mining"], {"AUS": .4, "CHN": .5, "CAN": .1}),
    ("MU", "Micron", "stock", "equity", ["semis"], {"USA": .45, "CHN": .1, "TWN": .15, "HKG": .1, "JPN": .1, "KOR": .1}),
    ("INTC", "Intel", "stock", "equity", ["semis"], {"USA": .27, "CHN": .27, "SGP": .2, "TWN": .1, "IRL": .08, "ISR": .08}),
    ("QCOM", "Qualcomm", "stock", "equity", ["semis"], {"CHN": .45, "KOR": .15, "USA": .1, "TWN": .1, "HKG": .1, "IND": .1}),
    ("GS", "Goldman Sachs", "stock", "equity", ["banks"], {"USA": .65, "GBR": .12, "DEU": .06, "JPN": .06, "HKG": .06, "IND": .05}),
    ("CAT", "Caterpillar", "stock", "equity", ["industrials"], {"USA": .4, "DEU": .1, "CHN": .08, "BRA": .08, "AUS": .08, "CAN": .08, "SAU": .06, "IND": .06, "GBR": .06}),
    ("BA", "Boeing", "stock", "equity", ["aerospace"], {"USA": .55, "CHN": .1, "ARE": .1, "GBR": .08, "IRL": .07, "IND": .05, "SAU": .05}),
]
ETFS = [
    ("SPY", "SPDR S&P 500 ETF", "equity", ["us_large", "index"], "broad_us"),
    ("QQQ", "Invesco QQQ Trust", "equity", ["us_tech", "index"], "tech_us"),
    ("IWM", "iShares Russell 2000", "equity", ["us_small", "index"], "domestic_us"),
    ("TQQQ", "ProShares UltraPro QQQ", "equity", ["levered", "us_tech"], "tech_us"),
    ("SQQQ", "ProShares UltraPro Short QQQ", "equity", ["inverse", "us_tech"], "tech_us"),
    ("VOO", "Vanguard S&P 500 ETF", "equity", ["us_large", "index"], "broad_us"),
    ("IVV", "iShares Core S&P 500", "equity", ["us_large", "index"], "broad_us"),
    ("VTI", "Vanguard Total Stock Market", "equity", ["us_total", "index"], "broad_us"),
    ("DIA", "SPDR Dow Jones Industrial", "equity", ["us_large", "index"], "broad_us"),
    ("EEM", "iShares MSCI Emerging Markets", "equity", ["em", "index"], "em"),
    ("EFA", "iShares MSCI EAFE", "equity", ["developed_ex_us", "index"], "eafe"),
    ("FXI", "iShares China Large-Cap", "equity", ["china"], "china"),
    ("EWJ", "iShares MSCI Japan", "equity", ["japan"], "japan"),
    ("EWZ", "iShares MSCI Brazil", "equity", ["brazil"], "brazil"),
    ("INDA", "iShares MSCI India", "equity", ["india"], "india"),
    ("VGK", "Vanguard FTSE Europe", "equity", ["europe"], "europe"),
    ("XLK", "Technology Select Sector SPDR", "equity", ["us_tech"], "tech_us"),
    ("XLF", "Financial Select Sector SPDR", "equity", ["us_financials"], "domestic_us"),
    ("XLE", "Energy Select Sector SPDR", "equity", ["us_energy"], "energy_us"),
    ("XLV", "Health Care Select Sector SPDR", "equity", ["us_health"], "domestic_us"),
    ("GLD", "SPDR Gold Shares", "metal", ["gold"], "gold"),
    ("SLV", "iShares Silver Trust", "metal", ["silver"], "silver"),
    ("USO", "United States Oil Fund", "energy", ["crude"], "crude"),
    ("TLT", "iShares 20+ Year Treasury", "rates", ["ust_long"], "ust"),
    ("IEF", "iShares 7-10 Year Treasury", "rates", ["ust_mid"], "ust"),
    ("SHY", "iShares 1-3 Year Treasury", "rates", ["ust_short"], "ust"),
    ("HYG", "iShares High Yield Corporate", "rates", ["credit_hy"], "ust"),
    ("LQD", "iShares Investment Grade Corporate", "rates", ["credit_ig"], "ust"),
    ("UUP", "Invesco DB US Dollar Bullish", "fx_usd", ["usd"], "usd"),
]
ETF_EXPOSURE = {
    "broad_us": {"USA": .62, "CHN": .05, "DEU": .04, "JPN": .04, "GBR": .04, "CAN": .04, "MEX": .03, "IND": .03, "KOR": .03, "FRA": .02, "TWN": .02, "IRL": .02, "AUS": .02},
    "tech_us": {"USA": .50, "CHN": .12, "TWN": .1, "KOR": .06, "JPN": .06, "DEU": .05, "SGP": .06, "IND": .05},
    "domestic_us": {"USA": .88, "CAN": .03, "GBR": .03, "DEU": .03, "MEX": .03},
    "energy_us": {"USA": .55, "SAU": .06, "QAT": .06, "CAN": .08, "GUY": .05, "KAZ": .05, "NGA": .05, "AUS": .05, "ARE": .05},
    "em": {"CHN": .30, "IND": .18, "TWN": .17, "KOR": .11, "BRA": .05, "SAU": .04, "ZAF": .03, "MEX": .02, "IDN": .02, "THA": .02, "MYS": .02, "ARE": .02, "TUR": .02},
    "eafe": {"JPN": .22, "GBR": .14, "FRA": .11, "DEU": .09, "CHE": .09, "AUS": .08, "NLD": .05, "SWE": .04, "DNK": .04, "ESP": .03, "ITA": .03, "HKG": .03, "SGP": .02, "ISR": .03},
    "china": {"CHN": .8, "HKG": .2}, "japan": {"JPN": 1.0}, "brazil": {"BRA": 1.0}, "india": {"IND": 1.0},
    "europe": {"GBR": .2, "FRA": .15, "DEU": .14, "CHE": .14, "NLD": .08, "SWE": .06, "DNK": .06, "ESP": .06, "ITA": .06, "NOR": .02, "BEL": .03},
    "gold": {"USA": .1, "CHN": .22, "IND": .18, "CHE": .1, "ZAF": .07, "AUS": .08, "RUS": .08, "CAN": .07, "PER": .05, "GHA": .05},
    "silver": {"MEX": .24, "PER": .15, "CHN": .13, "RUS": .06, "POL": .06, "AUS": .05, "USA": .12, "CHL": .05, "IND": .14},
    "crude": {"USA": .2, "SAU": .12, "RUS": .1, "CAN": .06, "IRQ": .05, "ARE": .04, "IRN": .04, "KWT": .03, "XHRM": .15, "NOR": .02, "BRA": .02, "CHN": .17},
    "ust": {"USA": .8, "JPN": .08, "CHN": .06, "GBR": .06},
    "usd": {"USA": .4, "DEU": .15, "JPN": .15, "GBR": .1, "CHE": .05, "CAN": .05, "SWE": .05, "CHN": .05},
}
# futures: ticker, name, asset_class, tags, exposure template
FUTURES = [
    ("ES", "E-mini S&P 500", "equity", ["index"], "broad_us"), ("NQ", "E-mini Nasdaq-100", "equity", ["index"], "tech_us"),
    ("CL", "WTI Crude Oil", "energy", ["crude"], "crude"), ("GC", "Gold", "metal", ["gold"], "gold"),
    ("ZN", "10-Year T-Note", "rates", ["ust"], "ust"), ("RTY", "E-mini Russell 2000", "equity", ["index"], "domestic_us"),
    ("DX", "US Dollar Index", "fx_usd", ["usd"], "usd"), ("6E", "Euro FX", "fx_ex_usd", ["eur"], "eur"),
    ("6J", "Japanese Yen", "fx_ex_usd", ["jpy"], "jpy"), ("ZB", "30-Year T-Bond", "rates", ["ust"], "ust"),
    ("ZF", "5-Year T-Note", "rates", ["ust"], "ust"), ("ZT", "2-Year T-Note", "rates", ["ust"], "ust"),
    ("YM", "E-mini Dow", "equity", ["index"], "broad_us"), ("NG", "Natural Gas", "energy", ["gas"], "gas"),
    ("BZ", "Brent Crude", "energy", ["crude"], "crude"), ("SI", "Silver", "metal", ["silver"], "silver"),
    ("HG", "Copper", "metal", ["copper"], "copper"), ("6B", "British Pound", "fx_ex_usd", ["gbp"], "gbp"),
    ("6A", "Australian Dollar", "fx_ex_usd", ["aud"], "aud"), ("ZC", "Corn", "energy", ["grains"], "grains"),
    ("ZS", "Soybeans", "energy", ["grains"], "grains"),
]
FUT_EXPOSURE = {
    "eur": {"DEU": .3, "FRA": .2, "ITA": .15, "ESP": .1, "NLD": .1, "BEL": .05, "AUT": .05, "IRL": .05},
    "jpy": {"JPN": 1.0}, "gbp": {"GBR": 1.0}, "aud": {"AUS": .8, "CHN": .2},
    "gas": {"USA": .35, "QAT": .1, "RUS": .15, "AUS": .08, "NOR": .07, "DEU": .1, "JPN": .05, "CHN": .05, "XBOS": .05},
    "copper": {"CHL": .25, "PER": .1, "CHN": .4, "COD": .08, "USA": .07, "AUS": .05, "ZMB": .05},
    "grains": {"USA": .35, "BRA": .25, "ARG": .1, "UKR": .1, "CHN": .1, "RUS": .1},
}
BASKET = ["ES", "NQ", "RTY", "GC", "CL", "ZN", "DX", "6E", "6J"]
CHANNEL = {"equity": ("Earnings", "revenue"), "rates": ("Rates", "settlement"), "fx_usd": ("FX", "settlement"),
           "fx_ex_usd": ("FX", "settlement"), "energy": ("Commodity", "production"), "metal": ("Commodity", "production")}


def _norm(w: dict[str, float]) -> dict[str, float]:
    s = sum(w.values())
    return {k: round(v / s, 6) for k, v in w.items()}


def build_universe() -> dict:
    rows: list[dict] = []

    def add(t, n, mk, ac, tags, expo, liq):
        ch, basis = CHANNEL[ac]
        rows.append({"id": f"{mk}:{t}", "ticker": t, "name": n, "market": mk, "asset_class": ac, "tags": tags,
                     "liquidity_score": liq, "logo_uri": "",
                     "geo_exposure": [{"iso3": k, "weight": v, "primary_channel": ch, "basis": basis}
                                      for k, v in sorted(_norm(expo).items(), key=lambda kv: -kv[1])]})
    for i, (t, n, mk, ac, tags, expo) in enumerate(STOCKS):
        add(t, n, mk, ac, tags, expo, round(1 - i / len(STOCKS) * 0.9, 4))
    for i, (t, n, ac, tags, tpl) in enumerate(ETFS):
        add(t, n, "etf", ac, tags, ETF_EXPOSURE[tpl], round(1 - i / len(ETFS) * 0.9, 4))
    for i, (t, n, ac, tags, tpl) in enumerate(FUTURES):
        expo = ETF_EXPOSURE.get(tpl) or FUT_EXPOSURE[tpl]
        add(t, n, "future", ac, tags, expo, round(1 - i / len(FUTURES) * 0.8, 4))
    assert (len(STOCKS), len(ETFS), len(FUTURES)) == (39, 29, 21), (len(STOCKS), len(ETFS), len(FUTURES))
    return {"label": LABEL, "note": "exposures are analyst priors, not measured data; liquidity_score is rank-based placeholder",
            "default_basket": BASKET, "instruments": rows}


# ---------------------------------------------------------------- countries
CHOKEPOINTS = {"XHRM": "Strait of Hormuz", "XSUZ": "Suez Canal", "XMAL": "Strait of Malacca", "XPAN": "Panama Canal",
               "XBAB": "Bab-el-Mandeb", "XBOS": "Bosporus", "XTWN": "Taiwan Strait", "XCGH": "Cape of Good Hope"}


def build_countries() -> dict:
    import pycountry
    rows = [{"iso3": c.alpha_3, "name": c.name, "kind": "iso"} for c in pycountry.countries]
    rows.append({"iso3": "XKX", "name": "Kosovo", "kind": "territory"})
    rows += [{"iso3": k, "name": v, "kind": "chokepoint"} for k, v in CHOKEPOINTS.items()]
    return {"countries": sorted(rows, key=lambda r: r["iso3"])}


# ---------------------------------------------------------------- graph (typed, undirected, prior_v0)
EDGES = {
    "trade": [("USA", "CAN", .8), ("USA", "MEX", .8), ("USA", "CHN", .6), ("USA", "JPN", .4), ("USA", "DEU", .4), ("USA", "KOR", .35),
              ("USA", "GBR", .35), ("USA", "IND", .3), ("USA", "VNM", .3), ("USA", "TWN", .3), ("CHN", "JPN", .5), ("CHN", "KOR", .55),
              ("CHN", "DEU", .45), ("CHN", "AUS", .55), ("CHN", "VNM", .5), ("CHN", "TWN", .5), ("CHN", "IND", .35), ("CHN", "BRA", .4),
              ("CHN", "RUS", .4), ("CHN", "SGP", .3), ("CHN", "MYS", .35), ("CHN", "THA", .3), ("CHN", "IDN", .3), ("CHN", "CHL", .3),
              ("CHN", "ZAF", .2), ("CHN", "HKG", .6), ("DEU", "FRA", .5), ("DEU", "ITA", .4), ("DEU", "NLD", .5), ("DEU", "GBR", .3),
              ("DEU", "POL", .4), ("DEU", "CHE", .3), ("DEU", "ESP", .3), ("FRA", "ESP", .35), ("FRA", "ITA", .35), ("GBR", "IRL", .3),
              ("JPN", "KOR", .3), ("JPN", "THA", .25), ("KOR", "VNM", .3), ("IND", "ARE", .3), ("BRA", "ARG", .35), ("MEX", "CAN", .15),
              ("AUS", "JPN", .35), ("CAN", "GBR", .15)],
    "energy": [("RUS", "DEU", .35), ("RUS", "CHN", .4), ("RUS", "TUR", .3), ("RUS", "POL", .2), ("RUS", "IND", .3), ("SAU", "CHN", .4),
               ("SAU", "IND", .35), ("SAU", "JPN", .35), ("SAU", "KOR", .35), ("QAT", "JPN", .3), ("QAT", "IND", .3), ("QAT", "KOR", .25),
               ("ARE", "JPN", .25), ("ARE", "IND", .25), ("IRQ", "IND", .3), ("IRQ", "CHN", .3), ("KWT", "CHN", .2), ("USA", "DEU", .25),
               ("USA", "JPN", .2), ("USA", "KOR", .2), ("NOR", "GBR", .3), ("NOR", "DEU", .3), ("DZA", "ITA", .3), ("AZE", "ITA", .2),
               ("XHRM", "SAU", .6), ("XHRM", "IRN", .6), ("XHRM", "QAT", .6), ("XHRM", "ARE", .5), ("XHRM", "KWT", .5), ("XHRM", "IRQ", .5),
               ("XHRM", "CHN", .4), ("XHRM", "IND", .4), ("XHRM", "JPN", .4), ("XHRM", "KOR", .4), ("XSUZ", "EGY", .5), ("XSUZ", "ITA", .2),
               ("XBAB", "YEM", .4), ("XBAB", "SAU", .3)],
    "financial": [("USA", "GBR", .6), ("USA", "JPN", .5), ("USA", "CHE", .4), ("USA", "CAN", .4), ("USA", "HKG", .3), ("USA", "SGP", .3),
                  ("USA", "IRL", .35), ("USA", "DEU", .35), ("USA", "FRA", .3), ("USA", "AUS", .25), ("USA", "KOR", .2), ("GBR", "CHE", .4),
                  ("GBR", "DEU", .35), ("GBR", "FRA", .35), ("GBR", "IRL", .3), ("GBR", "HKG", .3), ("JPN", "GBR", .3), ("JPN", "SGP", .2),
                  ("HKG", "CHN", .6), ("HKG", "SGP", .3), ("DEU", "NLD", .3), ("DEU", "LUX", .3), ("FRA", "LUX", .25), ("CHE", "DEU", .3),
                  ("ARE", "GBR", .2), ("USA", "CYM", .3), ("ITA", "DEU", .3), ("ESP", "DEU", .25)],
    "fx_funding": [("USA", "JPN", .6), ("USA", "DEU", .6), ("USA", "GBR", .55), ("USA", "CHE", .5), ("USA", "CAN", .5), ("USA", "CHN", .4),
                   ("USA", "KOR", .4), ("USA", "MEX", .4), ("USA", "BRA", .35), ("USA", "SGP", .35), ("USA", "AUS", .35), ("USA", "IND", .3),
                   ("USA", "TUR", .3), ("USA", "ZAF", .25), ("USA", "IDN", .25), ("USA", "THA", .2), ("USA", "ARG", .2), ("USA", "EGY", .2)],
    "sanctions": [("USA", "RUS", .6), ("USA", "IRN", .6), ("USA", "PRK", .4), ("USA", "VEN", .4), ("DEU", "RUS", .5), ("FRA", "RUS", .4),
                  ("GBR", "RUS", .4), ("USA", "CHN", .35), ("JPN", "RUS", .3), ("USA", "SYR", .2)],
    "supply_chain": [("TWN", "USA", .5), ("TWN", "CHN", .45), ("TWN", "JPN", .3), ("TWN", "KOR", .25), ("KOR", "CHN", .4), ("KOR", "USA", .3),
                     ("JPN", "CHN", .35), ("JPN", "USA", .3), ("NLD", "TWN", .3), ("NLD", "KOR", .2), ("NLD", "CHN", .2), ("MYS", "SGP", .3),
                     ("MYS", "USA", .2), ("VNM", "CHN", .35), ("VNM", "USA", .3), ("DEU", "CHN", .3), ("MEX", "USA", .5), ("XTWN", "TWN", .6),
                     ("XMAL", "SGP", .5), ("XMAL", "CHN", .3), ("XMAL", "JPN", .3), ("XPAN", "USA", .3), ("XCGH", "ZAF", .3), ("COD", "CHN", .3),
                     ("CHL", "CHN", .3), ("IDN", "CHN", .3), ("UKR", "EGY", .2), ("UKR", "TUR", .2), ("XBOS", "TUR", .4), ("XBOS", "UKR", .3)],
    "cyber": [("USA", "RUS", .3), ("USA", "CHN", .3), ("USA", "IRN", .2), ("USA", "PRK", .2), ("GBR", "RUS", .25), ("DEU", "RUS", .25),
              ("USA", "GBR", .3), ("USA", "ISR", .25), ("JPN", "CHN", .2), ("KOR", "PRK", .3), ("UKR", "RUS", .35)],
}


def build_graph() -> dict:
    edges = [{"a": a, "b": b, "type": t, "weight": w} for t, lst in EDGES.items() for a, b, w in lst]
    return {"label": LABEL, "note": "typed edges are analyst priors; replace with BIS/Comtrade/TIC derived weights",
            "edges": edges}


# ---------------------------------------------------------------- transmission matrix R[family][channel][asset_class]
# +1 polarity = tightening / escalation / supply-adverse / risk-negative. Signs are economic priors, not estimates.
def _r(eq, rt, fu, fx, en, me):
    return {"equity": eq, "rates": rt, "fx_usd": fu, "fx_ex_usd": fx, "energy": en, "metal": me}


R = {
    "Monetary": {"Rates": _r(-.6, -.9, .6, -.6, -.2, -.6), "Liquidity": _r(-.5, -.5, .5, -.5, -.2, -.4), "FX": _r(-.3, -.2, .7, -.7, -.1, -.4),
                 "_": _r(-.4, -.7, .5, -.5, -.15, -.4)},
    "RatesCredit": {"Rates": _r(-.5, -.9, .5, -.5, -.2, -.5), "Liquidity": _r(-.6, -.4, .5, -.5, -.2, -.3), "RiskSentiment": _r(-.7, .3, .4, -.4, -.3, .2),
                    "_": _r(-.5, -.6, .4, -.4, -.2, -.3)},
    "EconData": {"Rates": _r(-.4, -.7, .5, -.5, .1, -.4), "Earnings": _r(-.3, -.3, .2, -.2, .1, -.1), "RiskSentiment": _r(-.4, -.3, .3, -.3, .1, -.2),
                 "_": _r(-.35, -.55, .4, -.4, .1, -.3)},
    "Fundamental": {"Commodity": _r(-.3, -.2, .1, -.1, .9, .4), "Earnings": _r(-.6, -.1, .1, -.1, -.1, -.1), "_": _r(-.3, -.15, .1, -.1, .4, .2)},
    "Cyber": {"RiskSentiment": _r(-.7, .3, .2, -.2, -.2, .3), "SupplyChain": _r(-.4, .1, .1, -.1, .2, .1), "_": _r(-.5, .2, .15, -.15, 0, .2)},
    "Geopolitical": {"RiskSentiment": _r(-.7, .4, .3, -.3, .6, .6), "Commodity": _r(-.4, .1, .1, -.1, .9, .4), "SupplyChain": _r(-.4, 0, .1, -.1, .5, .3),
                     "Sanctions": _r(-.3, .1, .1, -.1, .5, .3), "_": _r(-.5, .2, .2, -.2, .5, .4)},
    "Geoeconomic": {"Sanctions": _r(-.4, .1, .2, -.2, .5, .3), "SupplyChain": _r(-.5, 0, .1, -.1, .4, .2), "Commodity": _r(-.3, 0, .1, -.1, .7, .3),
                    "RiskSentiment": _r(-.5, .2, .2, -.2, .2, .2), "_": _r(-.4, .1, .15, -.15, .3, .2)},
}


def build_misc() -> None:
    def dump(name: str, obj: dict) -> None:
        (OUT / name).write_text(yaml.safe_dump(obj, sort_keys=False, width=120))
    dump("coefficients.yaml", {
        "version": "map_core_v1", "label": LABEL, "kappa": 1.0, "gamma": 0.7, "z_cap": 3.0,
        "spillover": {"lambda": 0.3, "per_source_cap": 0.6, "hops": 2},
        "loc_factor": {"primary": 1.0, "affected": 0.5},
        "default_basket": BASKET, "top_n_liquid": 25,
        "magnitude": {
            "cyber": {"severity": .4, "systemic_reach": .25, "market_cap_at_risk": .2, "sector_criticality": .15},
            "geopolitical": {"escalation": .45, "trend": .15, "proximity": .25, "nuclear_actor": .15},
            "geoeconomic": {"trade_gdp": .4, "sector_criticality": .3, "retaliation": .3, "trade_gdp_saturation": 0.05},
        },
        "calibration_target": {"busy_day_median": 40.0}})
    dump("horizons.yaml", {"Overnight": {"lookback_h": 12, "forward_h": 14, "forward_weight": 0.8},
                           "RTH": {"lookback_h": 6, "forward_h": 7, "forward_weight": 1.0},
                           "Daily": {"lookback_h": 24, "forward_h": 24, "forward_weight": 0.8},
                           "Weekly": {"lookback_h": 72, "forward_h": 120, "forward_weight": 0.9}})
    dump("half_lives.yaml", {"label": LABEL, "family_hours": {"Monetary": 96, "RatesCredit": 24, "EconData": 12, "Fundamental": 24, "Cyber": 48,
                                                              "Geopolitical": 168, "Geoeconomic": 336},
                             "subfamily_hours": {"sanctions": 504, "tariff": 504, "cyber_ongoing": 96, "cb_decision": 120, "scheduled_data": 12}})
    dump("transmission_matrix.yaml", {"label": LABEL, "polarity_note": "+1 = tightening/escalation/supply-adverse/risk-negative", "R": R})
    dump("lenses.yaml", {
        "AllMacro": {"families": "all", "default_theme": "C"},
        "MonetaryLiquidity": {"families": ["Monetary", "RatesCredit"], "default_theme": "A"},
        "RealEconomy": {"families": ["EconData", "Fundamental"], "default_theme": "C"},
        "EnergyCommodities": {"families": ["Fundamental", "Geopolitical", "Geoeconomic"], "channels": ["Commodity", "SupplyChain", "Sanctions"],
                              "default_theme": "B"},
        "Geopolitical": {"families": ["Geopolitical"], "default_theme": "A"},
        "Geoeconomic": {"families": ["Geoeconomic"], "default_theme": "B"},
        "Cyber": {"families": ["Cyber"], "default_theme": "A"}})
    # 6 axes banded on z-like values (low < lo, high > hi); 16 first-match rules. Priors, not estimates.
    band = lambda lo, hi: {"low": lo, "high": hi}  # noqa: E731
    dump("regimes.yaml", {
        "label": LABEL,
        "axes": {"growth": band(-0.5, 0.5), "inflation": band(-0.5, 0.5), "policy": band(-0.5, 0.5),
                 "liquidity": band(-0.5, 0.5), "credit": band(-0.5, 0.5), "geopolitics": band(-0.5, 0.5)},
        "min_known_axes": 4,
        "rules": [
            {"name": "Systemic Stress", "when": {"credit": ["high"], "liquidity": ["low"]}},
            {"name": "Liquidity Crunch", "when": {"liquidity": ["low"], "policy": ["high"]}},
            {"name": "Geopolitical Shock", "when": {"geopolitics": ["high"]}},
            {"name": "Stagflation", "when": {"growth": ["low"], "inflation": ["high"]}},
            {"name": "Overheating", "when": {"growth": ["high"], "inflation": ["high"], "policy": ["high"]}},
            {"name": "Hawkish Tightening", "when": {"policy": ["high"], "inflation": ["high"]}},
            {"name": "Policy Pivot Easing", "when": {"policy": ["low"], "growth": ["low"]}},
            {"name": "Deflation Scare", "when": {"growth": ["low"], "inflation": ["low"]}},
            {"name": "Credit Squeeze", "when": {"credit": ["high"]}},
            {"name": "Goldilocks", "when": {"growth": ["high"], "inflation": ["low", "mid"]}},
            {"name": "Reflation", "when": {"growth": ["mid", "high"], "inflation": ["high"]}},
            {"name": "Liquidity Flush", "when": {"liquidity": ["high"], "policy": ["low"]}},
            {"name": "Soft Landing", "when": {"growth": ["mid"], "inflation": ["low"], "policy": ["mid", "high"]}},
            {"name": "Slowdown", "when": {"growth": ["low"]}},
            {"name": "Disinflation", "when": {"inflation": ["low"]}},
            {"name": "Neutral / Transition", "when": {}}]})


if __name__ == "__main__":
    (OUT / "universe_seed.json").write_text(json.dumps(build_universe(), indent=1))
    (OUT / "countries.json").write_text(json.dumps(build_countries(), indent=1))
    (OUT / "graph_seed.yaml").write_text(yaml.safe_dump(build_graph(), sort_keys=False, width=120))
    build_misc()
    print("ok", sorted(p.name for p in OUT.iterdir()))
