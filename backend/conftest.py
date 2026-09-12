"""Shared pytest fixtures for Nestfind backend."""

import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def clear_cache_between_tests():
    """Keep DRF ScopedRateThrottle history from leaking across tests."""
    cache.clear()
    yield
    cache.clear()
