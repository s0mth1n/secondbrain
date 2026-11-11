#!/usr/bin/env bash
# execution/agy-proxy.py
# Local HTTP proxy for Antigravity CLI — eliminates TTY hangs, enforces safe mounts,
# prevents --sandbox + --dangerously-skip-permissions bypass, and returns structured JSON.
# Zero external dependencies — runs on Python 3.8+ standard library.
# Usage: python3 execution/agy-proxy.py [--port 18765]
""":"
exec python3 "$0" "$@"
"""

from __future__ import annotations
import argparse
import json
import os
import subprocess
import sys
import time
import http.server
from pathlib import Path
from typing import Any

VAULT_MOUNT = f"{Path.home()}/secondbrain:/sebrain:ro"
AGY_BIN = "agy"
LOG_DIR = Path.home() / ".secondbrain"
LOG_FILE = LOG_DIR / "agy-proxy.log"

BANNED_FLAGS = {"--dangerously-skip-permissions"}

def ensure_log_dir() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)

def log(msg: str) -> None:
    ensure_log_dir()
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    entry = f"[{ts}] {msg}\n"
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(entry)
    except OSError:
        pass
    print(entry, end="", file=sys.stderr)

def run_agy(prompt: str, timeout: int = 120, extra_flags: list[str] | None = None) -> dict[str, Any]:
    flags = extra_flags or []
    for flag in flags:
        if flag in BANNED_FLAGS:
            raise ValueError(f"Refused: flag '{flag}' is banned by proxy safety policy")

    cmd = [
        AGY_BIN,
        "--mount", VAULT_MOUNT,
        "--print-timeout", str(timeout),
        "-p", prompt,
        *flags
    ]

    log(f"EXEC: {' '.join(cmd[:4])} ... (prompt length={len(prompt)})")
    start = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout + 10,
            text=True
        )
        elapsed = time.monotonic() - start
        log(f"DONE: exit={proc.returncode} elapsed={elapsed:.1f}s")
        return {
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "exit_code": proc.returncode,
            "elapsed": round(elapsed, 2)
        }
    except subprocess.TimeoutExpired:
        elapsed = time.monotonic() - start
        log(f"TIMEOUT: after {elapsed:.1f}s")
        return {
            "stdout": "",
            "stderr": f"Subprocess timed out after {elapsed:.1f}s",
            "exit_code": -1,
            "elapsed": round(elapsed, 2)
        }
    except FileNotFoundError:
        log("ERROR: agy executable not found in PATH")
        return {
            "stdout": "",
            "stderr": "agy executable not found in PATH",
            "exit_code": -2,
            "elapsed": 0.0
        }

class ProxyHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass

    def do_POST(self) -> None:
        if self.path != "/run":
            self.send_response(404)
            self.end_headers()
            return

        try:
            content_len = int(self.headers.get("Content-Length", 0))
            body_bytes = self.rfile.read(content_len)
            body = json.loads(body_bytes.decode("utf-8")) if body_bytes else {}
            prompt = body.get("prompt", "")
            if not prompt:
                self._send_json(400, {"error": "Missing required 'prompt' field"})
                return

            timeout = int(body.get("timeout", 120))
            flags = body.get("flags", [])
            result = run_agy(prompt=prompt, timeout=timeout, extra_flags=flags)
            self._send_json(200, result)
        except ValueError as e:
            self._send_json(400, {"error": str(e)})
        except json.JSONDecodeError:
            self._send_json(400, {"error": "Invalid JSON body"})
        except Exception as e:
            self._send_json(500, {"error": f"Internal proxy error: {e}"})

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_json(200, {
                "status": "ok",
                "service": "agy-proxy",
                "vault_mount": VAULT_MOUNT,
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            })
        else:
            self.send_response(404)
            self.end_headers()

    def _send_json(self, status: int, data: dict[str, Any]) -> None:
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

def main() -> None:
    parser = argparse.ArgumentParser(description="Antigravity API proxy server")
    parser.add_argument("--port", type=int, default=18765, help="Port to listen on (default 18765)")
    args = parser.parse_args()

    ensure_log_dir()
    log(f"Starting agy-proxy on http://127.0.0.1:{args.port}")
    server = http.server.HTTPServer(("127.0.0.1", args.port), ProxyHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log("Shutting down agy-proxy...")
    finally:
        server.server_close()

if __name__ == "__main__":
    main()
