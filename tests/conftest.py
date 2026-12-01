from datetime import date

import pytest

from config.loader import load_costs, load_instruments
from data.synthetic import generate_bars


@pytest.fixture(scope="session")
def instruments():
    return load_instruments()


@pytest.fixture(scope="session")
def mnq(instruments):
    return instruments["MNQ"]


@pytest.fixture(scope="session")
def costs():
    return load_costs()


@pytest.fixture(scope="session")
def bars_30d(mnq):
    return generate_bars(mnq, date(2025, 1, 6), 30, seed=1)
