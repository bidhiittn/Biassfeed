from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from enum import StrEnum


class Market(StrEnum):
    STOCK = "stock"
    ETF = "etf"
    FUTURE = "future"


class Horizon(StrEnum):
    OVERNIGHT = "Overnight"
    RTH = "RTH"
    DAILY = "Daily"
    WEEKLY = "Weekly"


class Family(StrEnum):
    MONETARY = "Monetary"
    RATES_CREDIT = "RatesCredit"
    ECON_DATA = "EconData"
    FUNDAMENTAL = "Fundamental"
    CYBER = "Cyber"
    GEOPOLITICAL = "Geopolitical"
    GEOECONOMIC = "Geoeconomic"


class Channel(StrEnum):
    RATES = "Rates"
    FX = "FX"
    COMMODITY = "Commodity"
    RISK_SENTIMENT = "RiskSentiment"
    SUPPLY_CHAIN = "SupplyChain"
    SANCTIONS = "Sanctions"
    LIQUIDITY = "Liquidity"
    EARNINGS = "Earnings"


class Lens(StrEnum):
    ALL_MACRO = "AllMacro"
    MONETARY_LIQUIDITY = "MonetaryLiquidity"
    REAL_ECONOMY = "RealEconomy"
    ENERGY_COMMODITIES = "EnergyCommodities"
    GEOPOLITICAL = "Geopolitical"
    GEOECONOMIC = "Geoeconomic"
    CYBER = "Cyber"


FAMILIES = tuple(Family)


@dataclass(frozen=True)
class SourceRef:
    publisher: str
    url: str
    retrieved_at_utc: str
    license: str = ""


@dataclass(frozen=True)
class GeoExposure:
    iso3: str
    weight: float
    primary_channel: Channel
    basis: str


@dataclass(frozen=True)
class Instrument:
    id: str
    ticker: str
    name: str
    market: Market
    asset_class: str  # equity | rates | fx_usd | fx_ex_usd | energy | metal
    liquidity_score: float
    geo_exposure: tuple[GeoExposure, ...] = ()
    tags: tuple[str, ...] = ()
    logo_uri: str = ""


@dataclass(frozen=True)
class MacroEvent:
    """One sourced macro fact. Polarity: +1 = tightening/escalation/supply-adverse/risk-negative.

    `scheduled` marks calendar events that may lie in the future; their outcome is unknown, so the
    engine forces their polarity to 0 until they occur. Unscheduled future events carry no weight.
    """
    id: str
    family: Family
    title: str
    iso3_primary: tuple[str, ...]
    t_event: dt.datetime
    magnitude: float
    sources: tuple[SourceRef, ...]
    channel: Channel = Channel.RISK_SENTIMENT
    iso3_affected: tuple[str, ...] = ()
    direction: float = 0.0
    confidence: float = 1.0
    half_life_h: float | None = None
    subfamily: str | None = None
    scheduled: bool = False
    structural: bool = False
    synthetic: bool = False

    def __post_init__(self) -> None:
        if not self.sources:
            raise ValueError("MacroEvent requires at least one source (no unsourced events)")
        if self.t_event.tzinfo is None:
            raise ValueError("t_event must be timezone-aware")
        if not 0.0 <= self.magnitude <= 1.0:
            raise ValueError("magnitude must be in [0,1]")
        if not -1.0 <= self.direction <= 1.0:
            raise ValueError("direction must be in [-1,1]")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be in [0,1]")
        if self.half_life_h is not None and self.half_life_h <= 0:
            raise ValueError("half_life_h must be positive")
        if not self.iso3_primary:
            raise ValueError("an event needs at least one primary location")


@dataclass(frozen=True)
class Driver:
    kind: str  # "primary" | "spillover"
    title: str
    points: float
    share: float
    family: Family | None = None
    channel: Channel | None = None
    event_id: str | None = None
    edge_type: str | None = None
    source_iso3: str | None = None


@dataclass
class CountryScore:
    iso3: str
    horizon: Horizon
    impact: float  # 0..100 salience (not a forecast)
    direction: float  # -1 headwind .. +1 tailwind for the selected assets
    family_contrib: dict[Family, float] = field(default_factory=dict)
    drivers: list[Driver] = field(default_factory=list)  # ranked, shares sum to 1
    as_of: dt.datetime | None = None
    has_data: bool = True  # False = outside coverage ("no data"), which is NOT the same as calm
    primary_impact: float = 0.0
    spillover_impact: float = 0.0
