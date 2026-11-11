#!/usr/bin/env bash

# relay.sh
# Manages multi-agent baton passes (relay/batons/), STATE.md dashboard, handoffs, and git history.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VAULT_DIR="${SECOND_BRAIN_DIR:-${REPO_ROOT}}"
VAULT_PATH="${VAULT_DIR}/brain"
VAULT_ROOT="${VAULT_DIR}"
VAULT="${VAULT_DIR}"
RELAY_DIR="${VAULT_DIR}/relay"
BATONS_DIR="${RELAY_DIR}/batons"
STATE_FILE="${RELAY_DIR}/STATE.md"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

mkdir -p "$RELAY_DIR" "$BATONS_DIR"

if [[ $# -eq 0 ]]; then
    echo "Usage:"
    echo "  $0 status"
    echo "  $0 stamp --agent <name> --summary <summary> [--project <project>] [--task <task>] [--repo <repo>]"
    echo "  $0 handoff --from <agent> --to <target_agent> --task <description>"
    echo "  $0 sync"
    exit 1
fi

COMMAND=$1
shift

if [[ "$COMMAND" == "status" ]]; then
    python3 "${SCRIPT_DIR}/relay_sync.py" sync >/dev/null 2>&1 || true
    echo "--- CURRENT MULTI-AGENT RELAY STATE ---"
    cat "$STATE_FILE"
    echo "---------------------------------------"
    exit 0

elif [[ "$COMMAND" == "sync" ]]; then
    python3 "${SCRIPT_DIR}/relay_sync.py" sync
    git -C "$VAULT_DIR" add "$STATE_FILE" "$BATONS_DIR"
    if ! git -C "$VAULT_DIR" diff --cached --quiet; then
        git -C "$VAULT_DIR" commit -m "relay: sync multi-agent batons dashboard"
        echo "[OK] Relay state synced and committed to git"
    fi
    exit 0

elif [[ "$COMMAND" == "stamp" ]]; then
    AGENT="unknown"
    SUMMARY="No summary provided"
    PROJECT=""
    TASK=""
    REPO=""

    CLEAR_HANDOFF=0

    while [[ $# -gt 0 ]]; do
        case $1 in
            --agent)
                AGENT="$2"
                shift 2
                ;;
            --summary)
                SUMMARY="$2"
                shift 2
                ;;
            --project)
                PROJECT="$2"
                shift 2
                ;;
            --task)
                TASK="$2"
                shift 2
                ;;
            --repo)
                REPO="$2"
                shift 2
                ;;
            --clear-handoff)
                CLEAR_HANDOFF=1
                shift
                ;;
            *)
                echo "[ERROR] Unknown option: $1"
                exit 1
                ;;
        esac
    done

    ARGS=("--agent" "$AGENT" "--summary" "$SUMMARY")
    if [[ -n "$PROJECT" ]]; then ARGS+=("--project" "$PROJECT"); fi
    if [[ -n "$TASK" ]]; then ARGS+=("--task" "$TASK"); fi
    if [[ -n "$REPO" ]]; then ARGS+=("--repo" "$REPO"); fi
    if [[ $CLEAR_HANDOFF -eq 1 ]]; then ARGS+=("--clear-handoff"); fi

    python3 "${SCRIPT_DIR}/relay_sync.py" stamp "${ARGS[@]}"

    # Stage relay files and commit
    git -C "$VAULT_DIR" add "$RELAY_DIR"
    if [[ -f "${VAULT_DIR}/.work/todo.jsonl" ]]; then
        git -C "$VAULT_DIR" add "${VAULT_DIR}/.work/todo.jsonl" 2>/dev/null || true
    fi
    if ! git -C "$VAULT_DIR" diff --cached --quiet; then
        git -C "$VAULT_DIR" commit -m "relay: baton stamp by ${AGENT} - ${SUMMARY}"
        echo "[OK] Relay baton committed to git"
    fi

elif [[ "$COMMAND" == "ack" ]]; then
    AGENT="unknown"
    while [[ $# -gt 0 ]]; do
        case $1 in
            --agent)
                AGENT="$2"
                shift 2
                ;;
            *)
                echo "[ERROR] Unknown option: $1"
                exit 1
                ;;
        esac
    done
    if [[ "$AGENT" == "unknown" ]]; then
        echo "[ERROR] Usage: $0 ack --agent <name>"
        exit 1
    fi
    python3 "${SCRIPT_DIR}/relay_sync.py" ack --agent "$AGENT"
    git -C "$VAULT_DIR" add "$RELAY_DIR"
    if ! git -C "$VAULT_DIR" diff --cached --quiet; then
        git -C "$VAULT_DIR" commit -m "relay: handoff acknowledged by ${AGENT}"
        echo "[OK] Relay handoff ack committed to git"
    fi
    exit 0

elif [[ "$COMMAND" == "handoff" ]]; then
    FROM_AGENT="unknown"
    TO_AGENT="unknown"
    TASK=""

    while [[ $# -gt 0 ]]; do
        case $1 in
            --from)
                FROM_AGENT="$2"
                shift 2
                ;;
            --to)
                TO_AGENT="$2"
                shift 2
                ;;
            --task)
                TASK="$2"
                shift 2
                ;;
            *)
                echo "[ERROR] Unknown option: $1"
                exit 1
                ;;
        esac
    done

    if [[ -z "$TASK" || "$FROM_AGENT" == "unknown" || "$TO_AGENT" == "unknown" ]]; then
        echo "[ERROR] Usage: $0 handoff --from <src> --to <target> --task <description>"
        exit 1
    fi

    python3 "${SCRIPT_DIR}/relay_sync.py" handoff --from-agent "$FROM_AGENT" --to-agent "$TO_AGENT" --task "$TASK"

    # Stage relay files and commit
    git -C "$VAULT_DIR" add "$RELAY_DIR"
    if [[ -f "${VAULT_DIR}/.work/todo.jsonl" ]]; then
        git -C "$VAULT_DIR" add "${VAULT_DIR}/.work/todo.jsonl" 2>/dev/null || true
    fi
    if ! git -C "$VAULT_DIR" diff --cached --quiet; then
        git -C "$VAULT_DIR" commit -m "relay: handoff from ${FROM_AGENT} to ${TO_AGENT} - ${TASK}"
        echo "[OK] Relay handoff committed to git"
    fi

else
    echo "[ERROR] Unknown command: $COMMAND"
    exit 1
fi
