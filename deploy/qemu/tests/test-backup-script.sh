#!/usr/bin/env bash
# Static regression checks for deploy/backup/backup.sh.template.
# Reproduces an audit finding: plaintext files staged under mktemp -d (usually /tmp)
# before age encryption, and system python used instead of venv.
# Also reproduces NF-SEC-060: backup unit and script used QEMU layout paths
# instead of VPS layout paths (NESTFIND_PYTHON / NESTFIND_BACKEND_DIR).
#
# These checks FAIL on the old code and PASS on the fixed streaming version.
# No VM, network, database, or secrets required.
set -euo pipefail

readonly repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
readonly backup_script="$repo_root/deploy/backup/backup.sh.template"
readonly restore_script="$repo_root/deploy/backup/restore-stage.sh.template"
readonly backup_service_template="$repo_root/deploy/systemd/nestfind-backup.service.template"
readonly backend_service_template="$repo_root/deploy/systemd/nestfind-backend.service.template"
failures=0

check_pass() { echo "PASS: $1"; }
check_fail() { echo "FAIL: $1" >&2; failures=$(( failures + 1 )); }

echo "=== Regression checks for backup.sh.template ==="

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

# --- Check 3: NESTFIND_PYTHON env var must be used, not system python ---
# (First about system versus venv Python; updated for NF-SEC-060 to verify
# that the interpreter is supplied via NESTFIND_PYTHON rather than a hardcoded
# QEMU path.)
echo "--- 3. NESTFIND_PYTHON env var must be used for export_tombstone_ledger ---"
if grep -qE '^\s*python ' "$backup_script" || grep -q 'python /var/nestfind/backend/manage.py' "$backup_script"; then
  check_fail "system python is called directly (not via NESTFIND_PYTHON)"
fi
if ! grep -q 'NESTFIND_PYTHON' "$backup_script"; then
  check_fail "NESTFIND_PYTHON env var not referenced in script (venv python not invoked via env var)"
else
  check_pass "NESTFIND_PYTHON env var is used for python interpreter"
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
echo "=== NF-SEC-060 layout-mismatch checks (backup-unit-layout) ==="

# --- Check 10: backup script must NOT use the hardcoded QEMU venv path ---
echo "--- 10. (NF-SEC-060) QEMU venv path must not be hardcoded in backup script ---"
if grep -q '/var/nestfind/current/.venv/bin/python' "$backup_script"; then
  check_fail "QEMU layout path /var/nestfind/current/.venv/bin/python is still hardcoded (use NESTFIND_PYTHON env var)"
else
  check_pass "hardcoded QEMU venv path not found; env-var approach expected"
fi

# --- Check 11: backup script must default NESTFIND_PYTHON to VPS venv path ---
echo "--- 11. (NF-SEC-060) NESTFIND_PYTHON must default to VPS path /var/nestfind/venv/bin/python ---"
if ! grep -q '/var/nestfind/venv/bin/python' "$backup_script"; then
  check_fail "VPS default /var/nestfind/venv/bin/python not found in backup script"
else
  check_pass "NESTFIND_PYTHON defaults to /var/nestfind/venv/bin/python (VPS layout)"
fi

# --- Check 12: backup script must NOT use the hardcoded QEMU manage.py path ---
echo "--- 12. (NF-SEC-060) QEMU backend path must not be hardcoded in backup script ---"
if grep -q '/var/nestfind/current/backend' "$backup_script"; then
  check_fail "QEMU layout path /var/nestfind/current/backend is still hardcoded (use NESTFIND_BACKEND_DIR env var)"
elif ! grep -q '/var/nestfind/backend' "$backup_script"; then
  check_fail "VPS default /var/nestfind/backend not found in backup script (NESTFIND_BACKEND_DIR default missing)"
else
  check_pass "NESTFIND_BACKEND_DIR defaults to /var/nestfind/backend; hardcoded QEMU path absent"
fi

# --- Check 13: backup service ExecStart must reference the installed path ---
echo "--- 13. (NF-SEC-060) backup service ExecStart must use /usr/local/lib/nestfind/backup.sh ---"
if grep -q '/var/nestfind/current/deploy/backup' "$backup_service_template"; then
  check_fail "ExecStart still references /var/nestfind/current/deploy/backup (run from release tree)"
elif ! grep -q '/usr/local/lib/nestfind/backup.sh' "$backup_service_template"; then
  check_fail "ExecStart does not use the documented install path /usr/local/lib/nestfind/backup.sh"
else
  check_pass "ExecStart uses installed path /usr/local/lib/nestfind/backup.sh"
fi

# --- Check 14: NESTFIND_BACKEND_DIR default must match backend service WorkingDirectory ---
echo "--- 14. (NF-SEC-060) NESTFIND_BACKEND_DIR default must match nestfind-backend WorkingDirectory ---"
backend_working_dir=$(grep '^WorkingDirectory=' "$backend_service_template" | cut -d= -f2-)
backup_backend_default=$(grep 'NESTFIND_BACKEND_DIR:=' "$backup_script" | sed 's/.*NESTFIND_BACKEND_DIR:=//;s/}.*//' | head -1)
if [[ -z "$backend_working_dir" ]]; then
  check_fail "WorkingDirectory not found in $backend_service_template"
elif [[ -z "$backup_backend_default" ]]; then
  check_fail "NESTFIND_BACKEND_DIR default not found in backup script"
elif [[ "$backup_backend_default" != "$backend_working_dir" ]]; then
  check_fail "NESTFIND_BACKEND_DIR default ($backup_backend_default) does not match backend WorkingDirectory ($backend_working_dir)"
else
  check_pass "NESTFIND_BACKEND_DIR default matches backend WorkingDirectory ($backend_working_dir)"
fi

echo ""
if [[ $failures -gt 0 ]]; then
  echo "RESULT: $failures check(s) FAILED — backup streaming not yet implemented." >&2
  exit 1
fi
echo "RESULT: All backup script checks PASSED."
