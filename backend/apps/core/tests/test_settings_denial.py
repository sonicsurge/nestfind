"""NF-SEC-040 — pytest refuses ambient DATABASE_URL without NESTFIND_TEST_DATABASE_URL."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[3]


def test_pytest_refuses_missing_test_database_url():
    env = os.environ.copy()
    env.pop("NESTFIND_TEST_DATABASE_URL", None)
    env["DATABASE_URL"] = "postgres://nestfind:nestfind@127.0.0.1:5432/nestfind"
    env["NESTFIND_LOAD_DOTENV"] = "0"
    env["PYTHONPATH"] = str(BACKEND_ROOT)
    # Import the fail-closed module the same way pytest.ini would.
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import config.test_settings",
        ],
        cwd=str(BACKEND_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    combined = result.stderr + result.stdout
    assert "NESTFIND_TEST_DATABASE_URL is required" in combined
