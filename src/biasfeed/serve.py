"""Run API + client on synthetic data: python -m biasfeed.serve [port]"""
from __future__ import annotations

import datetime as dt
import sys
from wsgiref.simple_server import make_server

from .api import create_app
from .pipeline import Pipeline
from .synth import SynthWorld


def main(port: int = 8000, days: int = 40) -> None:
    w = SynthWorld(start=dt.date(2025, 6, 2), end=dt.date(2025, 12, 31))
    p = Pipeline(w)
    p.run_period(w.days[5], w.days[5 + days])
    print(f"synthetic data ready: {p.stats}. http://localhost:{port}")
    make_server("0.0.0.0", port, create_app(p.store, p.led, w.cal)).serve_forever()


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8000)
