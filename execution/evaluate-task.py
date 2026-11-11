#!/usr/bin/env python3
# execution/evaluate-task.py
# Deterministic evaluation harness to prevent LLM self-grading loops.
# Usage: evaluate-task.py <rubric_json_file> <target_dir>

import sys, os, json, subprocess

if len(sys.argv) < 3:
    print(f"Usage: {sys.argv[0]} <rubric_json_file> <target_dir>", file=sys.stderr)
    sys.exit(1)

rubric_file = sys.argv[1]
target_dir = sys.argv[2]

try:
    with open(rubric_file, 'r') as f:
        rubric = json.load(f)
except Exception as e:
    print(f"Error loading rubric: {e}", file=sys.stderr)
    sys.exit(1)

total = len(rubric.get("checks", []))
passed = 0

print(f"Evaluating {target_dir} against {rubric_file}...\n")

for check in rubric.get("checks", []):
    ctype = check.get("type")
    name = check.get("name", "Unnamed Check")
    status = "FAIL"
    detail = ""
    
    if ctype == "file_exists":
        path = os.path.join(target_dir, check.get("path", ""))
        if os.path.exists(path):
            status = "PASS"
            passed += 1
        else:
            detail = f"File not found: {path}"
            
    elif ctype == "file_contains":
        path = os.path.join(target_dir, check.get("path", ""))
        pattern = check.get("pattern", "")
        if os.path.exists(path):
            with open(path, 'r') as f:
                if pattern in f.read():
                    status = "PASS"
                    passed += 1
                else:
                    detail = f"Pattern '{pattern}' not found in {path}"
        else:
            detail = f"File not found: {path}"
            
    elif ctype == "command_success":
        cmd = check.get("command", "")
        try:
            res = subprocess.run(cmd, shell=True, cwd=target_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if res.returncode == 0:
                status = "PASS"
                passed += 1
            else:
                detail = f"Command failed with code {res.returncode}. Stderr: {res.stderr.decode()[:100]}"
        except Exception as e:
            detail = f"Command execution error: {e}"
    else:
        detail = f"Unknown check type: {ctype}"
        
    print(f"[{status}] {name}")
    if status == "FAIL" and detail:
        print(f"       -> {detail}")

print(f"\nScore: {passed}/{total} ({int(passed/total*100) if total > 0 else 100}%)")
if passed == total and total > 0:
    print("STATUS: VERIFIED")
    sys.exit(0)
else:
    print("STATUS: FAILED")
    sys.exit(1)
