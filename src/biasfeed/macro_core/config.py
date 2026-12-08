from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import yaml

from .types import Channel, GeoExposure, Instrument, Market

DEFAULT_DIR = Path(__file__).resolve().parents[3] / "config" / "map"


@dataclass
class MapConfig:
    coef: dict
    horizons: dict
    half_lives: dict
    R: dict
    lenses: dict
    regimes: dict
    universe: dict[str, Instrument]
    countries: dict[str, dict]
    edges: list[dict]
    basket: list[str]
    dir: Path

    @property
    def version(self) -> str:
        return self.coef["version"]


def _instrument(d: dict) -> Instrument:
    return Instrument(
        id=d["id"], ticker=d["ticker"], name=d["name"], market=Market(d["market"]), asset_class=d["asset_class"],
        liquidity_score=d["liquidity_score"], tags=tuple(d.get("tags", ())), logo_uri=d.get("logo_uri", ""),
        geo_exposure=tuple(GeoExposure(g["iso3"], g["weight"], Channel(g["primary_channel"]), g["basis"])
                           for g in d["geo_exposure"]))


def load_map_config(path: str | Path = DEFAULT_DIR) -> MapConfig:
    p = Path(path)
    y = lambda n: yaml.safe_load((p / n).read_text())  # noqa: E731
    uni = json.loads((p / "universe_seed.json").read_text())
    coef = y("coefficients.yaml")
    insts = {i["id"]: _instrument(i) for i in uni["instruments"]}
    basket_ids = [next(k for k, v in insts.items() if v.ticker == t and v.market == Market.FUTURE)
                  for t in coef["default_basket"]]
    return MapConfig(
        coef=coef, horizons=y("horizons.yaml"), half_lives=y("half_lives.yaml"), R=y("transmission_matrix.yaml")["R"],
        lenses=y("lenses.yaml"), regimes=y("regimes.yaml"), universe=insts,
        countries={c["iso3"]: c for c in json.loads((p / "countries.json").read_text())["countries"]},
        edges=y("graph_seed.yaml")["edges"], basket=basket_ids, dir=p)
