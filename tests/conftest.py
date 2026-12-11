import pytest

from msas.config import Config
from msas.pipeline import run


@pytest.fixture(scope="session")
def result():
    return run(Config(seed=42))
