#!/usr/bin/env bash
# install.sh — Setup Second Brain CLI and Index
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"

echo "=== Installing Second Brain ==="
echo "Vault location: ${ROOT_DIR}"

mkdir -p "${BIN_DIR}"
chmod +x "${ROOT_DIR}/execution/"*.sh "${ROOT_DIR}/execution/"*.py "${ROOT_DIR}/execution/sb"
chmod 644 "${ROOT_DIR}/execution/README.md" "${ROOT_DIR}/execution/edge-vocab.txt" 2>/dev/null || true

# Set up Python virtual environment and dependencies
if [ ! -d "${ROOT_DIR}/.venv" ]; then
    echo "Setting up Python virtual environment..."
    python3 -m venv "${ROOT_DIR}/.venv"
fi
if [ -f "${ROOT_DIR}/requirements.txt" ]; then
    echo "Installing Python dependencies..."
    "${ROOT_DIR}/.venv/bin/pip" install -q -r "${ROOT_DIR}/requirements.txt"
fi

# Create symlink in ~/.local/bin/sb
ln -sf "${ROOT_DIR}/execution/sb" "${BIN_DIR}/sb"
echo "[OK] Symlinked 'sb' CLI to ${BIN_DIR}/sb"

# Install pre-commit hook if in a git repository
if [ -d "${ROOT_DIR}/.git" ]; then
    mkdir -p "${ROOT_DIR}/.git/hooks"
    cat > "${ROOT_DIR}/.git/hooks/pre-commit" << 'HOOK_EOF'
#!/usr/bin/env bash
set -euo pipefail
VAULT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PYTHON_BIN="${VAULT_DIR}/.venv/bin/python"
[[ -x "$PYTHON_BIN" ]] || PYTHON_BIN="python3"

echo "[pre-commit] Running secondbrain CI validation gate..."
if ! "$PYTHON_BIN" "${VAULT_DIR}/execution/compile-index.py" --check; then
    echo "" >&2
    echo "=================================================================" >&2
    echo "[pre-commit] REJECTED: BOOT_INDEX.md is out of sync with note frontmatter!" >&2
    echo "Run 'sb boot-index' or 'sb clean' to update BOOT_INDEX.md." >&2
    echo "=================================================================" >&2
    exit 1
fi

rc=0
"${VAULT_DIR}/execution/ci-validate.sh" || rc=$?
if [[ $rc -eq 2 ]]; then
    echo "" >&2
    echo "=================================================================" >&2
    echo "[pre-commit] REJECTED: Second Brain CI validation found errors!" >&2
    echo "Check the report above." >&2
    echo "=================================================================" >&2
    exit 1
elif [[ $rc -eq 1 ]]; then
    echo "[pre-commit] CI validation reported warnings only; committing." >&2
fi
echo "[pre-commit] All Second Brain health checks passed."

if [[ -f "${VAULT_DIR}/execution/check-placement.sh" ]]; then
    echo "[pre-commit] Checking note placement..."
    if ! bash "${VAULT_DIR}/execution/check-placement.sh"; then
        exit 1
    fi
fi
HOOK_EOF
    chmod +x "${ROOT_DIR}/.git/hooks/pre-commit"
    echo "[OK] Installed git pre-commit health check hook"
fi

# Compile boot index
echo "Compiling boot index catalog..."
"${ROOT_DIR}/.venv/bin/python" "${ROOT_DIR}/execution/compile-index.py"

# Build initial SQLite FTS5 database
echo "Building initial FTS5 search index..."
"${ROOT_DIR}/execution/build-fts.sh" --rebuild "${ROOT_DIR}" >/dev/null

# Validate initial vault integrity
echo "Validating vault health..."
"${ROOT_DIR}/execution/ci-validate.sh" "${ROOT_DIR}/brain"

echo ""
echo "=== Setup Complete! ==="
echo "Make sure ${BIN_DIR} is in your PATH."
echo "Run 'sb help' to get started."
