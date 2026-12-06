"""Shared test helpers. pytest loads this file automatically."""

from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixtures() -> Path:
    """Path to the folder of fake test plugins."""
    return FIXTURES
