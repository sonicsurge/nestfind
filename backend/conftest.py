"""Shared pytest fixtures for Nestfind backend."""

import shutil

import pytest
from django.conf import settings
from django.core.cache import caches


@pytest.fixture(autouse=True)
def clear_cache_between_tests():
    """Keep DRF ScopedRateThrottle history from leaking across tests."""
    for cache in caches.all():
        cache.clear()
    yield
    for cache in caches.all():
        cache.clear()


@pytest.fixture(scope="session", autouse=True)
def remove_test_artifacts():
    """The test settings own a unique temporary media root per invocation."""
    yield
    artifact_root = getattr(settings, "TEST_ARTIFACT_ROOT", None)
    if artifact_root:
        shutil.rmtree(artifact_root, ignore_errors=True)
