"""
seed_demo credential-safety checks.

Reproducing tests:
  - no literal fixture passwords remain in seed_demo.py source
  - seed_demo refuses when production_settings is active + NESTFIND_TESTING=1
    but the QEMU rehearsal marker file is absent

Acceptance tests (run after the fix):
  - seed_demo accepts production_settings + NESTFIND_TESTING=1 when the marker
    exists and writes a mode-0600 credentials file containing no known literals
"""

import ast
import os
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from apps.accounts.models import User
from apps.scouts.chat_services import list_messages
from apps.scouts.models import ScoutBrief

SEED_DEMO_PATH = (
    Path(__file__).resolve().parent.parent  # apps/listings
    / "management"
    / "commands"
    / "seed_demo.py"
)

# Passwords that were hardcoded in early versions of seed_demo.py.
KNOWN_LITERAL_PASSWORDS = (
    "DemoAdmin123!",
    "DemoPoster123!",
    "DemoScout123!",
    "DemoSeeker123!",
    "DemoStudent123!",
    "DemoPending123!",
    "DemoLetter123!",
)


# ---------------------------------------------------------------------------
# Static checks — no literal passwords in source (reproducing tests).
# ---------------------------------------------------------------------------


def test_no_literal_staff_passwords_in_seed_demo_source():
    """seed_demo.py must not contain any hardcoded fixture password strings."""
    source = SEED_DEMO_PATH.read_text()
    for pattern in KNOWN_LITERAL_PASSWORDS:
        assert pattern not in source, (
            f"Hardcoded password {pattern!r} still present in seed_demo.py. "
            "Fixture passwords must be generated per run."
        )


def test_ast_no_demo_password_literals():
    """No string literal matching a known demo password exists in the AST."""

    def _string_literals(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value
        for child in ast.iter_child_nodes(node):
            yield from _string_literals(child)

    source = SEED_DEMO_PATH.read_text()
    tree = ast.parse(source)
    for literal in _string_literals(tree):
        assert literal not in KNOWN_LITERAL_PASSWORDS, (
            f"Hardcoded password {literal!r} still present in seed_demo.py AST."
        )


# ---------------------------------------------------------------------------
# Runtime checks — production settings + no marker → refuse (reproducing test).
# ---------------------------------------------------------------------------


def test_seed_demo_refuses_production_settings_without_marker(monkeypatch, tmp_path):
    """
    When DJANGO_SETTINGS_MODULE=config.production_settings is active and
    NESTFIND_TESTING=1 but the rehearsal marker file is absent, seed_demo must
    raise CommandError mentioning the rehearsal marker.
    """
    absent_marker = str(tmp_path / "absent-rehearsal.marker")
    monkeypatch.setenv("NESTFIND_TESTING", "1")
    monkeypatch.setenv("DJANGO_SETTINGS_MODULE", "config.production_settings")
    monkeypatch.setenv("NESTFIND_REHEARSAL_MARKER", absent_marker)
    # Confirm the marker does not exist.
    assert not os.path.exists(absent_marker)
    with override_settings(DEBUG=False), pytest.raises(CommandError, match="rehearsal marker"):
        call_command("seed_demo")


# ---------------------------------------------------------------------------
# Acceptance — marker present → command runs; credentials file is 0600.
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_seed_demo_accepts_marker_and_writes_0600_credentials(monkeypatch, tmp_path):
    """
    When the rehearsal marker exists, seed_demo runs under production
    settings + NESTFIND_TESTING=1 and writes a mode-0600 credentials file that
    references fixture emails but contains none of the known literal passwords.
    """
    marker = tmp_path / "rehearsal.marker"
    marker.write_text("qemu-bootstrap\n")
    creds_out = str(tmp_path / "demo-credentials")

    monkeypatch.setenv("NESTFIND_TESTING", "1")
    monkeypatch.setenv("DJANGO_SETTINGS_MODULE", "config.production_settings")
    monkeypatch.setenv("NESTFIND_REHEARSAL_MARKER", str(marker))

    with override_settings(DEBUG=False):
        call_command("seed_demo", credentials_out=creds_out)

    assert os.path.exists(creds_out), "Credentials file was not written"
    actual_mode = oct(os.stat(creds_out).st_mode & 0o777)
    assert actual_mode == oct(0o600), f"Expected mode 0600, got {actual_mode}"

    contents = Path(creds_out).read_text()
    assert "demo.admin@nestfind.local" in contents
    for pattern in KNOWN_LITERAL_PASSWORDS:
        assert pattern not in contents, (
            f"Known literal password {pattern!r} written to credentials file."
        )


# ---------------------------------------------------------------------------
# --if-needed — used by the Docker demo and scripts/local.sh on every start.
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_if_needed_seeds_once_and_keeps_the_saved_logins(tmp_path, capsys):
    creds_out = tmp_path / "demo-credentials"
    call_command("seed_demo", if_needed=True, credentials_out=str(creds_out))
    first = creds_out.read_text()
    users = User.objects.count()

    call_command("seed_demo", if_needed=True, credentials_out=str(creds_out))

    # Scouts read only what was written after they were assigned (ADR-009).
    brief = ScoutBrief.objects.get(client__email="demo.seeker@nestfind.local")
    seen = list_messages(brief.chat_thread, brief=brief, caller=brief.assigned_scout)
    assert len(seen) == brief.chat_thread.messages.count() > 0

    assert "already loaded" in capsys.readouterr().out
    assert creds_out.read_text() == first
    assert User.objects.count() == users

    with pytest.raises(CommandError, match="reserved demo identity"):
        call_command("seed_demo", credentials_out=str(creds_out))


@pytest.mark.django_db
def test_interrupted_seed_leaves_no_demo_accounts(tmp_path):
    unwritable = tmp_path / "missing-folder" / "demo-credentials"
    with pytest.raises(FileNotFoundError):
        call_command("seed_demo", credentials_out=str(unwritable))
    assert not User.objects.filter(email__endswith="@nestfind.local").exists()
