#!/usr/bin/env python3
import json
import os
import glob
from collections import defaultdict
from pathlib import Path

def main():
    # Honor SECOND_BRAIN_DIR like every other script in this directory.
    # Previously hardcoded $HOME/secondbrain, so running the fold against a
    # test vault would read and write the real one.
    vault_dir = Path(os.environ.get("SECOND_BRAIN_DIR") or (Path(__file__).resolve().parent.parent))
    work_dir = vault_dir / ".work"
    docs_dir = vault_dir / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    
    tasks = {}
    
    # Read todo files
    for file_path in glob.glob(str(work_dir / "*.jsonl")):
        with open(file_path, 'r') as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    task = json.loads(line)
                    # Use last seen state for a given ID (union merge might cause duplicates/updates)
                    if 'id' in task:
                        tasks[task['id']] = task
                except json.JSONDecodeError:
                    pass

    # Render roadmap
    output = ["# Work Roadmap\n", "Generated from `.work/todo.jsonl`\n"]
    
    status_groups = defaultdict(list)
    for t in tasks.values():
        status = t.get('status', 'todo')
        status_groups[status].append(t)
        
    for status in ['todo', 'in_progress', 'done']:
        output.append(f"## {status.replace('_', ' ').title()}\n")
        group = status_groups.get(status, [])
        for task in group:
            owner = f" (@{task.get('owner')})" if 'owner' in task else ""
            title = task.get('title', 'Unknown Task')
            task_id = task.get('id', '')
            box = "- [x]" if status == "done" else "- [ ]"
            output.append(f"{box} **{title}**{owner} `#{task_id}`")
            if 'notes' in task:
                output.append(f"  - {task['notes']}")
        output.append("")
        
    with open(docs_dir / "roadmap.md", "w") as f:
        f.write("\n".join(output))
        
    print(f"Roadmap generated at {docs_dir / 'roadmap.md'}")

if __name__ == "__main__":
    main()
