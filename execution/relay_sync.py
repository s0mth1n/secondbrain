#!/usr/bin/env python3
"""
relay_sync.py
Synchronizes individual agent batons from relay/batons/*.md into the unified relay/STATE.md dashboard.
Supports stamping batons and recording agent handoffs.
"""

import sys
import os
import glob
import re
import json
from datetime import datetime, timezone
from pathlib import Path

_script_dir = Path(__file__).resolve().parent
_repo_root = _script_dir.parent
_default_vault = _repo_root if (_repo_root / "INDEX.md").exists() else Path.home() / "secondbrain"
VAULT_DIR = Path(os.environ.get("SECOND_BRAIN_DIR") or _default_vault)
RELAY_DIR = os.path.join(VAULT_DIR, "relay")
BATONS_DIR = os.path.join(RELAY_DIR, "batons")
STATE_FILE = os.path.join(RELAY_DIR, "STATE.md")
HISTORY_FILE = os.path.join(RELAY_DIR, "HISTORY.md")
TODO_FILE = os.path.join(VAULT_DIR, ".work", "todo.jsonl")


def load_batons():
    batons = []
    if not os.path.isdir(BATONS_DIR):
        return batons

    for f in sorted(glob.glob(os.path.join(BATONS_DIR, "*.md"))):
        try:
            with open(f, "r", encoding="utf-8") as fp:
                content = fp.read()
        except OSError:
            continue

        agent_m = re.search(r"\*\*Agent\*\*:\s*(.+)", content)
        proj_m = re.search(r"\*\*Active Project\*\*:\s*(.+)", content)
        repo_m = re.search(r"\*\*Repository\*\*:\s*(.+)", content)
        upd_m = re.search(r"\*\*Last Updated\*\*:\s*(.+)", content)
        task_m = re.search(r"\*\*Active Task\*\*:\s*(.+)", content)
        handoff_m = re.search(r"\*\*Pending Handoffs\*\*:\s*(.+)", content)

        agent = agent_m.group(1).strip() if agent_m else os.path.splitext(os.path.basename(f))[0]
        project = proj_m.group(1).strip() if proj_m else "unknown"
        repo = repo_m.group(1).strip() if repo_m else ""
        updated = upd_m.group(1).strip() if upd_m else "unknown"
        task = task_m.group(1).strip() if task_m else "None"
        handoff = handoff_m.group(1).strip() if handoff_m else "None"

        batons.append({
            "agent": agent,
            "project": project,
            "repo": repo,
            "updated": updated,
            "task": task,
            "handoff": handoff,
            "file": f,
            "content": content
        })
    return batons


def render_state_dashboard(batons):
    lines = [
        "# Multi-Agent Relay State",
        "",
        "## Active Agent Batons",
        "",
        "| Agent | Active Project | Last Updated | Current Focus | Pending Handoff |",
        "|---|---|---|---|---|"
    ]

    for b in batons:
        # truncate task if too long for table
        task_short = b['task'][:60] + "..." if len(b['task']) > 60 else b['task']
        handoff_short = b['handoff'][:30] + "..." if len(b['handoff']) > 30 else b['handoff']
        lines.append(f"| **{b['agent']}** | `{b['project']}` | {b['updated']} | {task_short} | {handoff_short} |")

    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## Details by Agent")
    lines.append("")

    for b in batons:
        lines.append(f"### {b['agent'].capitalize()} (`{b['project']}`)")
        lines.append(f"- **Repository**: `{b['repo']}`")
        lines.append(f"- **Last Updated**: {b['updated']}")
        lines.append(f"- **Active Task**: {b['task']}")
        lines.append(f"- **Pending Handoffs**: {b['handoff']}")
        lines.append("")
        
        # Extract body below headers if present
        body_parts = re.split(r"##\s+Status Details", b['content'])
        if len(body_parts) > 1:
            lines.append("#### Status Details & Next Steps")
            lines.append(body_parts[1].strip())
            lines.append("")

    return "\n".join(lines).strip() + "\n"


def sync_state():
    batons = load_batons()
    if not batons:
        return
    rendered = render_state_dashboard(batons)
    with open(STATE_FILE, "w", encoding="utf-8") as fp:
        fp.write(rendered)


def stamp_baton(agent, summary, project=None, repo=None, task=None, clear_handoff=False):
    os.makedirs(BATONS_DIR, exist_ok=True)
    baton_file = os.path.join(BATONS_DIR, f"{agent.lower()}.md")
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Read existing if present to preserve sections
    existing = ""
    current_proj = project or "unknown"
    current_repo = repo or ""
    handoffs = "None"

    if os.path.isfile(baton_file):
        with open(baton_file, "r", encoding="utf-8") as fp:
            existing = fp.read()
        if not project:
            m = re.search(r"\*\*Active Project\*\*:\s*(.+)", existing)
            if m: current_proj = m.group(1).strip()
        if not repo:
            m = re.search(r"\*\*Repository\*\*:\s*(.+)", existing)
            if m: current_repo = m.group(1).strip()
        if not clear_handoff:
            m = re.search(r"\*\*Pending Handoffs\*\*:\s*(.+)", existing)
            if m: handoffs = m.group(1).strip()

    # If task not passed explicitly, use summary
    if not task:
        task = summary

    content = f"""# Baton: {agent.lower()}

- **Agent**: {agent.lower()}
- **Active Project**: {current_proj}
- **Repository**: {current_repo}
- **Last Updated**: {timestamp}
- **Active Task**: {task}
- **Pending Handoffs**: {handoffs}

## Status Details
- **Latest Summary**: {summary}
"""
    with open(baton_file, "w", encoding="utf-8") as fp:
        fp.write(content)

    # Append to history
    with open(HISTORY_FILE, "a", encoding="utf-8") as fp:
        fp.write(f"### {timestamp} - {agent.lower()} ({current_proj})\n{summary}\n\n")

    sync_state()
    print(f"[OK] Baton updated and synced for agent: {agent}")


def record_handoff(src_agent, dest_agent, task_desc):
    os.makedirs(BATONS_DIR, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    dest_file = os.path.join(BATONS_DIR, f"{dest_agent.lower()}.md")

    # Update or create destination baton with pending handoff
    if os.path.isfile(dest_file):
        with open(dest_file, "r", encoding="utf-8") as fp:
            dest_content = fp.read()
        new_handoff = f"{task_desc} (from {src_agent} at {timestamp})"
        if re.search(r"\*\*Pending Handoffs\*\*:", dest_content):
            dest_content = re.sub(r"\*\*Pending Handoffs\*\*:\s*.*", f"**Pending Handoffs**: {new_handoff}", dest_content)
        else:
            dest_content += f"\n- **Pending Handoffs**: {new_handoff}\n"
        with open(dest_file, "w", encoding="utf-8") as fp:
            fp.write(dest_content)
    else:
        # Seed baton initialization for destination agent
        stamp_baton(dest_agent, f"Incoming handoff from {src_agent}: {task_desc}", task=f"[HANDOFF] {task_desc}")

    # Append to todo.jsonl
    os.makedirs(os.path.dirname(TODO_FILE), exist_ok=True)
    with open(TODO_FILE, "a", encoding="utf-8") as fp:
        fp.write(json.dumps({
            "timestamp": timestamp,
            "action": "handoff",
            "from": src_agent,
            "to": dest_agent,
            "task": task_desc
        }) + "\n")

    # Append to history
    with open(HISTORY_FILE, "a", encoding="utf-8") as fp:
        fp.write(f"### {timestamp} - HANDOFF ({src_agent} -> {dest_agent})\n{task_desc}\n\n")

    sync_state()
    print(f"[OK] Handoff recorded from {src_agent} -> {dest_agent}: '{task_desc}'")


def ack_handoff(agent):
    os.makedirs(BATONS_DIR, exist_ok=True)
    baton_file = os.path.join(BATONS_DIR, f"{agent.lower()}.md")
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    if not os.path.isfile(baton_file):
        print(f"[WARN] No baton file found for {agent}")
        return

    with open(baton_file, "r", encoding="utf-8") as fp:
        content = fp.read()

    prev_handoff = "None"
    m = re.search(r"\*\*Pending Handoffs\*\*:\s*(.+)", content)
    if m:
        prev_handoff = m.group(1).strip()

    if prev_handoff == "None":
        print(f"[INFO] No pending handoff to acknowledge for {agent}")
        return

    content = re.sub(r"\*\*Pending Handoffs\*\*:\s*.*", "**Pending Handoffs**: None", content)
    content = re.sub(r"\*\*Last Updated\*\*:\s*.*", f"**Last Updated**: {timestamp}", content)

    with open(baton_file, "w", encoding="utf-8") as fp:
        fp.write(content)

    # Append to history
    with open(HISTORY_FILE, "a", encoding="utf-8") as fp:
        fp.write(f"### {timestamp} - HANDOFF_ACK ({agent.lower()})\nCleared handoff: {prev_handoff}\n\n")

    sync_state()
    print(f"[OK] Handoff cleared and acknowledged for agent {agent}: '{prev_handoff}'")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: relay_sync.py [sync|stamp|handoff|ack] [args...]")
        sys.exit(1)

    cmd = sys.argv[1]
    if cmd == "sync":
        sync_state()
        print("[OK] relay/STATE.md synchronized from batons")
    elif cmd == "stamp":
        import argparse
        parser = argparse.ArgumentParser()
        parser.add_argument("--agent", required=True)
        parser.add_argument("--summary", required=True)
        parser.add_argument("--project", default=None)
        parser.add_argument("--repo", default=None)
        parser.add_argument("--task", default=None)
        parser.add_argument("--clear-handoff", action="store_true", default=False)
        args = parser.parse_args(sys.argv[2:])
        stamp_baton(args.agent, args.summary, args.project, args.repo, args.task, args.clear_handoff)
    elif cmd == "handoff":
        import argparse
        parser = argparse.ArgumentParser()
        parser.add_argument("--from-agent", required=True)
        parser.add_argument("--to-agent", required=True)
        parser.add_argument("--task", required=True)
        args = parser.parse_args(sys.argv[2:])
        record_handoff(args.from_agent, args.to_agent, args.task)
    elif cmd == "ack":
        import argparse
        parser = argparse.ArgumentParser()
        parser.add_argument("--agent", required=True)
        args = parser.parse_args(sys.argv[2:])
        ack_handoff(args.agent)
    else:
        print(f"[ERROR] Unknown command: {cmd}")
        sys.exit(1)
