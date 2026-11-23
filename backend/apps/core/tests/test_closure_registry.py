"""PR-9.26 closure registry: map integrity + dependency pin smoke assertions."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
MAP_PATH = REPO_ROOT / "docs/security/pre-pr10/closure/FINDING-MAP.json"


def test_finding_map_has_each_id_exactly_once():
    node = subprocess.run(
        ["node", str(REPO_ROOT / "docs/security/pre-pr10/repro/validate-finding-map.mjs")],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert node.returncode == 0, node.stderr + node.stdout
    data = json.loads(MAP_PATH.read_text(encoding="utf-8"))
    ids = [f["id"] for f in data["findings"]]
    expected = [f"NF-SEC-{i:03d}" for i in range(1, 56)]
    assert sorted(ids) == expected
    assert len(set(ids)) == 55


def test_closed_findings_reference_existing_paths():
    data = json.loads(MAP_PATH.read_text(encoding="utf-8"))
    for entry in data["findings"]:
        if entry["status"] != "closed":
            continue
        for test_ref in entry["tests"]:
            path = test_ref.split("::", 1)[0]
            assert (REPO_ROOT / path).exists(), f"{entry['id']} -> {path}"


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
    # Patched line from PR-9.19 remediation plan.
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


def test_presentation_compose_binds_postgres_to_loopback():
    """NF-SEC-017 rehearsal half: presentation Postgres must not bind all interfaces."""
    compose = (
        REPO_ROOT
        / "docs/presentations/nestfind-development-progress/docker-compose.presentation.yml"
    ).read_text(encoding="utf-8")
    assert "127.0.0.1:55432:5432" in compose
    assert re.search(r'(?m)^\s*-\s*"55432:5432"\s*$', compose) is None
    root = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "127.0.0.1:5432:5432" in root
