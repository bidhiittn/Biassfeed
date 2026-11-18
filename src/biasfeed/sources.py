"""Mandatory ingestion registry: ALL 29 research sources (no source may be omitted or treated as optional).
URLs/feeds are best-known entry points and are UNVERIFIED (`verified=False`) until run against live servers.
`weights` express each source's relevance by asset class (primary = 1.0, other sources 0.4) per the asset-class mapping."""
from __future__ import annotations

from dataclasses import dataclass, field

ASSET_CLASSES = ("rates", "fx", "equities", "credit", "commodities", "vol_liq")
CATEGORIES = {"A": "Central bank research & market mechanics", "B": "Working-paper repositories & policy digests",
              "C": "Core academic journals", "D": "Institutional & macro-strategy series"}
# asset class -> primary source ids (heaviest weight), from the mapping spec
PRIMARY: dict[str, tuple[int, ...]] = {
    "rates": (1, 4, 28, 17, 7, 18),
    "fx": (8, 25, 15, 9, 16),
    "equities": (23, 11, 29),
    "credit": (15, 28, 26, 29, 2),
    "commodities": (6, 15, 16, 14, 29),
    "vol_liq": (3, 28, 24, 8),
}
# regime mode -> source ids elevated when that mode is active (dynamic weighting rules)
REGIME_BOOST: dict[str, tuple[int, ...]] = {
    "liquidity_crisis": (3, 4, 28, 8),
    "policy_inflection": (1, 6, 27, 18),
    "fiscal_trade_geo": (17, 16, 13, 15, 14),
}


@dataclass(frozen=True)
class Source:
    id: int
    name: str
    category: str
    kind: str  # rss | crossref | html | manual
    url: str
    horizon: str  # default: tactical | cyclical | secular
    school: str
    cadence_days: int  # expected gap between releases (self-audit)
    focus: str
    issn: str | None = None
    subsources: tuple[str, ...] = ()
    verified: bool = False

    def weight(self, asset_class: str) -> float:
        return 1.0 if self.id in PRIMARY[asset_class] else 0.4


def _s(i, name, cat, kind, url, horizon, school, cadence, focus, issn=None, sub=()):
    return Source(i, name, cat, kind, url, horizon, school, cadence, focus, issn, tuple(sub))


SOURCES: tuple[Source, ...] = (
    _s(1, "Federal Reserve Board: FEDS Notes", "A", "rss", "https://www.federalreserve.gov/econres/notes/feds-notes/default.htm", "tactical", "New Keynesian", 5, "reserves, QT, inflation decomposition, labor microstructure"),
    _s(2, "Federal Reserve Board: FEDS Working Papers", "A", "html", "https://www.federalreserve.gov/econres/feds/index.htm", "cyclical", "New Keynesian", 3, "DSGE, transmission lags, stress testing"),
    _s(3, "NY Fed: Liberty Street Economics", "A", "rss", "https://libertystreeteconomics.newyorkfed.org/feed/", "tactical", "Intermediary Asset Pricing", 3, "Treasury liquidity, dealers, repo, consumer credit, dollar funding"),
    _s(4, "NY Fed: Staff Reports", "A", "html", "https://www.newyorkfed.org/research/staff_reports", "cyclical", "Intermediary Asset Pricing", 7, "dealer balance sheets, curve dynamics, liquidity bottlenecks"),
    _s(5, "St. Louis Fed: Review & Economic Synopses", "A", "html", "https://research.stlouisfed.org/publications/", "cyclical", "Monetarist", 7, "velocity, fiscal-monetary interaction, expectations"),
    _s(6, "San Francisco Fed: FRBSF Economic Letter", "A", "rss", "https://www.frbsf.org/research-and-insights/publications/economic-letter/", "cyclical", "New Keynesian", 14, "Phillips curve, r*, labor tightness, trade linkages"),
    _s(7, "BIS: Quarterly Review", "A", "html", "https://www.bis.org/publ/qtrpdf/", "cyclical", "Post-Keynesian/Balance Sheet", 90, "cross-border flows, FX swap basis, NBFIs, global debt"),
    _s(8, "BIS: Working Papers & Bulletins", "A", "html", "https://www.bis.org/wnew.htm", "cyclical", "Post-Keynesian/Balance Sheet", 3, "monetary spillovers, CBDC, liquidity cycles, EM flows"),
    _s(9, "ECB: Economic Bulletin & Working Papers", "A", "rss", "https://www.ecb.europa.eu/pub/economic-bulletin/html/index.en.html", "cyclical", "New Keynesian", 14, "fragmentation, peripheral spreads, energy shocks"),
    _s(10, "Bank of England: Staff Working Papers & Quarterly Bulletin", "A", "html", "https://www.bankofengland.co.uk/working-paper", "cyclical", "New Keynesian", 7, "LDI, gilt functioning, UK stagflation"),
    _s(11, "NBER: Weekly Working Papers (Macro, Monetary, Asset Pricing)", "B", "html", "https://www.nber.org/papers", "secular", "Mixed", 7, "frontier macro-finance, factor anomalies"),
    _s(12, "NBER Digest & NBER Reporter", "B", "html", "https://www.nber.org/digest", "secular", "Mixed", 30, "policy implications of working papers"),
    _s(13, "CEPR: VoxEU Columns & Discussion Papers", "B", "rss", "https://cepr.org/voxeu", "tactical", "Mixed", 1, "rapid policy debates, trade, EU fiscal rules"),
    _s(14, "Brookings: Brookings Papers on Economic Activity", "B", "html", "https://www.brookings.edu/projects/bpea/", "secular", "Mixed", 90, "fiscal multipliers, macro anomalies"),
    _s(15, "IMF: WEO, GFSR & Working Papers", "B", "html", "https://www.imf.org/en/Publications", "cyclical", "Mixed", 7, "debt sustainability, sovereign-bank nexus, growth revisions"),
    _s(16, "PIIE: Policy Briefs & RealTime Economics", "B", "rss", "https://www.piie.com/publications", "tactical", "Mixed", 3, "trade policy, tariffs, currency valuation"),
    _s(17, "Hutchins Center (Brookings)", "B", "html", "https://www.brookings.edu/centers/hutchins-center-on-fiscal-monetary-policy/", "tactical", "Fiscal Theory of the Price Level", 7, "Treasury issuance, fiscal impulse, debt ceiling"),
    _s(18, "Journal of Monetary Economics", "C", "crossref", "https://api.crossref.org/journals/0304-3932/works", "secular", "New Keynesian", 30, "optimal policy rules, expectations, rigidities", "0304-3932"),
    _s(19, "American Economic Journal: Macroeconomics", "C", "crossref", "https://api.crossref.org/journals/1945-7707/works", "secular", "Mixed", 30, "business cycles, productivity shocks", "1945-7707"),
    _s(20, "American Economic Review & AER: Insights", "C", "crossref", "https://api.crossref.org/journals/0002-8282/works", "secular", "Mixed", 30, "paradigm-shifting findings", "0002-8282"),
    _s(21, "Quarterly Journal of Economics", "C", "crossref", "https://api.crossref.org/journals/0033-5533/works", "secular", "Mixed", 30, "empirical macro, inequality, growth", "0033-5533"),
    _s(22, "Journal of Political Economy", "C", "crossref", "https://api.crossref.org/journals/0022-3808/works", "secular", "Fiscal Theory of the Price Level", 30, "price theory, fiscal dominance, asset pricing", "0022-3808"),
    _s(23, "Journal of Finance & Journal of Financial Economics", "C", "crossref", "https://api.crossref.org/journals/0022-1082/works", "secular", "Intermediary Asset Pricing", 30, "intermediary asset pricing, liquidity premia, carry", "0022-1082"),
    _s(24, "Review of Financial Studies", "C", "crossref", "https://api.crossref.org/journals/0893-9454/works", "secular", "Intermediary Asset Pricing", 30, "microstructure, positioning, volatility regimes, tail risk", "0893-9454"),
    _s(25, "Journal of International Economics", "C", "crossref", "https://api.crossref.org/journals/0022-1996/works", "secular", "Mixed", 30, "exchange rates, UIP deviations, BoP crises", "0022-1996"),
    _s(26, "Journal of Money, Credit and Banking", "C", "crossref", "https://api.crossref.org/journals/0022-2879/works", "secular", "Post-Keynesian/Balance Sheet", 30, "bank regulation, credit creation, MMFs, lender of last resort", "0022-2879"),
    _s(27, "Kansas City Fed: Jackson Hole Symposium Papers", "D", "html", "https://www.kansascityfed.org/research/jackson-hole-economic-symposium/", "secular", "Mixed", 365, "regime shifts, demographics, r*, debt sustainability"),
    _s(28, "OFR: Working Papers & Briefs", "D", "html", "https://www.financialresearch.gov/working-papers/", "tactical", "Intermediary Asset Pricing", 7, "basis-trade leverage, repo clearing, MMF run risk, contagion"),
    _s(29, "Institutional Strategy Releases (combined)", "D", "html", "https://www.bridgewater.com/research-and-insights", "cyclical", "Mixed", 7, "portfolio translation of macro, factor tilts, regime mapping",
       sub=("Bridgewater Associates: Daily Observations", "Goldman Sachs Global Investment Research: Top of Mind", "AQR: Alternative Thinking & Research Papers", "PIMCO: Cyclical and Secular Outlooks")),
)
BY_ID = {s.id: s for s in SOURCES}
assert [s.id for s in SOURCES] == list(range(1, 30)), "registry must contain all 29 sources in order"


def by_category() -> dict[str, list[Source]]:
    out: dict[str, list[Source]] = {c: [] for c in CATEGORIES}
    for s in SOURCES:
        out[s.category].append(s)
    return out


@dataclass
class RegimeMode:
    active: set[str] = field(default_factory=set)

    def multiplier(self, source_id: int) -> float:
        return 1.5 if any(source_id in REGIME_BOOST[m] for m in self.active) else 1.0


def regime_modes(*, liquidity_stress: bool = False, policy_inflection: bool = False, fiscal_trade_geo: bool = False) -> RegimeMode:
    a = set()
    if liquidity_stress:
        a.add("liquidity_crisis")
    if policy_inflection:
        a.add("policy_inflection")
    if fiscal_trade_geo:
        a.add("fiscal_trade_geo")
    return RegimeMode(a)
