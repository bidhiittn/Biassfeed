import datetime as dt

import pytest

from biasfeed.pipeline import Pipeline
from biasfeed.synth import SynthWorld


@pytest.fixture(scope="session")
def world():
    return SynthWorld(start=dt.date(2024, 1, 2), end=dt.date(2024, 4, 30))


@pytest.fixture(scope="session")
def run(world):
    p = Pipeline(world)
    p.run_period(dt.date(2024, 1, 8), dt.date(2024, 4, 19))
    return p
