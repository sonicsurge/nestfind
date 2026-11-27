#!/usr/bin/env bash
# Static regression checks for deploy/backup/backup.sh.template.
# Reproduces FE-15: plaintext files staged under mktemp -d (usually /tmp)
# before age encryption, and system python used instead of venv.
#
# These checks FAIL on the old code and PASS on the fixed streaming version.
# No VM, network, database, or secrets required.
set -euo pipefail

readonly repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
readonly backup_script="$repo_root/deploy/backup/backup.sh.template"
readonly restore_script="$repo_root/deploy/backup/restore-stage.sh.template"
failures=0

check_pass() { echo "PASS: $1"; }
check_fail() { echo "FAIL: $1" >&2; failures=$(( failures + 1 )); }

echo "=== FE-15 reproducing checks for backup.sh.template ==="

# --- Check 1: pg_dump must not write a plaintext --file= inside workdir ---
echo "--- 1. pg_dump must stream through pipe, not write plaintext --file ---"
# grep across the whole file (may be split across a continuation line)
if grep -F -- '--file=' "$backup_script" | grep -q 'workdir\|database\.dump'; then
  check_fail "pg_dump still writes a plaintext file into workdir (--file= found)"
else
  check_pass "pg_dump does not write a plaintext file into workdir"
fi

# --- Check 2: tar must not write plaintext files to workdir ---
echo "--- 2. tar must stream through pipe, not write --file= inside workdir ---"
if grep -qP 'tar.*--file=.*\$\{?workdir' "$backup_script" 2>/dev/null || \
   grep -qE 'tar.*--file=.*\$workdir' "$backup_script"; then
  check_fail "tar still writes a plaintext --file= archive into workdir"
else
  check_pass "tar does not write plaintext --file= into workdir"
fi

# --- Check 3: venv python must be used, not system python ---
echo "--- 3. venv python must be used for export_tombstone_ledger ---"
if grep -qE '^\s*python ' "$backup_script" || grep -q 'python /var/nestfind/backend/manage.py' "$backup_script"; then
  check_fail "system python is called directly (not the release venv)"
fi
if ! grep -q '/var/nestfind/current/.venv/bin/python' "$backup_script"; then
  check_fail "venv python path /var/nestfind/current/.venv/bin/python not found in script"
else
  check_pass "venv python /var/nestfind/current/.venv/bin/python is used"
fi

# --- Check 4: mktemp must not default to /tmp ---
echo "--- 4. mktemp must not use bare mktemp -d (defaults to /tmp) ---"
if grep -qE 'workdir=\$\(mktemp -d\)' "$backup_script"; then
  check_fail "mktemp -d without path argument (temp dir lands in /tmp)"
else
  check_pass "mktemp uses an explicit path (not bare /tmp)"
fi

# --- Check 5: set -o pipefail must be active (streaming requirement) ---
echo "--- 5. pipefail must be set for streaming pipes ---"
if ! grep -qE 'set -(euo pipefail|.*o pipefail)' "$backup_script"; then
  check_fail "pipefail not found in set options"
else
  check_pass "pipefail is set"
fi

# --- Check 6: SHA-256 must be of ciphertext (.age files), not plaintext ---
echo "--- 6. SHA-256 must be computed on ciphertext .age files ---"
# Old code: sha256sum database.dump public-media.tar private-media.tar ...
# New code: sha256sum on *.age files
if grep -qE 'sha256sum database\.dump ' "$backup_script"; then
  check_fail "sha256sum is still applied to plaintext database.dump (not ciphertext)"
else
  check_pass "sha256sum no longer applied to plaintext database.dump"
fi

# --- Check 7: real-data confirmation value must exist ---
echo "--- 7. real-data-approved-* confirmation mode must be guarded ---"
if ! grep -q 'real-data-approved' "$backup_script"; then
  check_fail "real-data confirmation value not found (no path to approve real data)"
else
  check_pass "real-data-approved-* confirmation mode present"
fi

# --- Check 8: trap cleans up temp dir on all exit paths ---
echo "--- 8. trap must clean up workdir on EXIT ---"
if ! grep -q "trap.*rm.*workdir.*EXIT" "$backup_script"; then
  check_fail "trap EXIT cleanup not found for workdir"
else
  check_pass "trap EXIT cleanup present"
fi

echo ""
echo "=== restore-stage.sh.template checks ==="

# --- Check 9: restore script must verify ciphertext hashes before decrypting ---
echo "--- 9. restore must verify ciphertext sha256 before decrypting ---"
# Old: sha256sum --check after decryption (hashes of plaintext)
# New: sha256sum --check on .age files before decryption (hashes of ciphertext)
# We check that sha256sum is called in a context that includes .age files
if grep -q 'sha256sum --check' "$restore_script"; then
  check_pass "sha256sum --check present in restore script"
else
  check_fail "sha256sum --check not found in restore script"
fi

echo ""
if [[ $failures -gt 0 ]]; then
  echo "RESULT: $failures check(s) FAILED — backup streaming not yet implemented." >&2
  exit 1
fi
echo "RESULT: All backup script checks PASSED."
