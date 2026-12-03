from __future__ import annotations

import functools
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@functools.lru_cache(maxsize=None)
def convert(name: str):
    from mdconverter.formats import converter_for

    path = FIXTURES / name
    return converter_for(path)(path)


@pytest.fixture
def fixtures() -> Path:
    return FIXTURES
