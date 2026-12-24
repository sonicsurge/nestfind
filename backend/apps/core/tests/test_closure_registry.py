"""Finding map integrity, and checks on pinned dependency versions."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
MAP_PATH = REPO_ROOT / "docs/security/finding-map.json"


def test_finding_map_and_its_page_are_complete():
    """IDs are consecutive, listed tests exist, and findings.md is up to date."""
    node = subprocess.run(
        ["node", str(REPO_ROOT / "scripts/security/validate-finding-map.mjs")],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert node.returncode == 0, node.stderr + node.stdout


def test_every_finding_and_decision_named_in_the_code_is_explained():
    findings = {f["id"] for f in json.loads(MAP_PATH.read_text(encoding="utf-8"))["findings"]}
    decisions = {f"ADR-{path.name[:3]}" for path in (REPO_ROOT / "docs/adr").glob("0*.md")}
    named = subprocess.run(
        ["git", "grep", "-hoE", "NF-SEC-[0-9]{3}|ADR-[0-9]{3}", "--", "backend", "frontend",
         "deploy", "scripts", "e2e"],
        cwd=str(REPO_ROOT), capture_output=True, text=True, check=True,
    ).stdout.split()
    assert named
    assert set(named) <= findings | decisions


def test_requirements_lock_pins_reviewed_django():
    """NF-SEC-054: the lock matches the reviewed 5.2 patch, not only a scanner result."""
    reviewed = (REPO_ROOT / "backend/REVIEWED_DJANGO_RELEASE").read_text(encoding="utf-8").strip()
    lock = (REPO_ROOT / "backend/requirements.lock").read_text(encoding="utf-8")
    match = re.search(r"(?im)^django==([0-9.]+)", lock)
    assert match, "django pin missing from requirements.lock"
    assert match.group(1) == reviewed
    parts = [int(piece) for piece in reviewed.split(".")]
    assert parts[:2] == [5, 2]
    assert parts >= [5, 2, 19]


def test_requirements_lock_pins_drf():
    lock = (REPO_ROOT / "backend/requirements.lock").read_text(encoding="utf-8")
    match = re.search(r"(?im)^djangorestframework==([0-9.]+)", lock)
    assert match, "djangorestframework pin missing from requirements.lock"
    # 3.18.0 carried the unauthenticated exhaustion advisories; patched line is ≥3.18.3.
    parts = [int(p) for p in match.group(1).split(".")]
    assert parts >= [3, 18, 3], match.group(1)


def test_requirements_lock_pins_pillow():
    lock = (REPO_ROOT / "backend/requirements.lock").read_text(encoding="utf-8")
    assert "pillow==" in lock.lower() or "Pillow==" in lock


def test_frontend_next_version_is_patched():
    pkg = json.loads((REPO_ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    version = pkg["dependencies"]["next"]
    # First patched release for the advisories found in the security review.
    assert version.startswith("15.5.")
    patch = int(version.split(".")[2])
    assert patch >= 29


def test_env_production_example_lists_required_keys():
    text = (REPO_ROOT / ".env.production.example").read_text(encoding="utf-8")
    for key in (
        "SECRET_KEY",
        "DATABASE_URL",
        "PRIVACY_SUPPORT_EMAIL",
        "SECURITY_CACHE_URL",
        "TRUSTED_BFF_IPS",
    ):
        assert key in text


def test_ci_runs_full_and_runtime_npm_audit():
    """NF-SEC-047: CI must keep both npm audit gates as committed regressions."""
    workflow = (REPO_ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "npm audit --omit=dev" in workflow
    assert re.search(r"(?m)^\s+run:\s+npm audit\s*$", workflow)
    assert "pip-audit -r requirements.lock" in workflow


def test_compose_keeps_postgres_off_other_interfaces():
    """NF-SEC-017 local half: development binds loopback, the demo publishes nothing."""
    dev = (REPO_ROOT / "docker-compose.dev.yml").read_text(encoding="utf-8")
    assert "127.0.0.1:5432:5432" in dev
    assert re.search(r'(?m)^\s*-\s*"5432:5432"\s*$', dev) is None
    demo = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert re.findall(r"(?m)^\s*-\s*\"(.+:\d+)\"\s*$", demo) == [
        "127.0.0.1:${NESTFIND_PORT:-3000}:3000"
    ]
