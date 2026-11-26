"""NF-SEC-041 — product copy must not claim live-capture / liveness assurance."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]

# Affirmative claims only — denials ("not proof of liveness") are OK.
FORBIDDEN_PATTERNS = (
    r"(?<!\bnot a )(?<!\bnot )\blive selfie\b",
    r"\bliveness check passed\b",
    r"(?<!\bnot )\bproof of liveness\b",
    r"\bperforms?\s+liveness\b",
    r"\bprovides?\s+liveness\b",
)

PATHS = (
    "frontend/lib/content-defaults.ts",
    "backend/apps/content/defaults.py",
    "frontend/app/dashboard/poster/verification/page.tsx",
    "frontend/app/dashboard/admin/verification/[id]/page.tsx",
    "docs/security/data-flow-inventory.md",
)

# Surfaces that discuss verification must still deny liveness / live capture.
MUST_DENY_LIVENESS = {
    "frontend/lib/content-defaults.ts",
    "backend/apps/content/defaults.py",
    "frontend/app/dashboard/poster/verification/page.tsx",
    "frontend/app/dashboard/admin/verification/[id]/page.tsx",
}


def test_product_copy_does_not_claim_liveness():
    import re

    for rel in PATHS:
        text = (REPO_ROOT / rel).read_text(encoding="utf-8").lower()
        for pattern in FORBIDDEN_PATTERNS:
            assert not re.search(pattern, text), f"{rel} matches {pattern!r}"
        if rel in MUST_DENY_LIVENESS:
            assert "liveness" in text or "live-capture" in text or "live capture" in text
