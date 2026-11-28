"""Contract tests for the MCP stdio server (mcp_server.py).

Spawns the server as a subprocess over newline-delimited JSON-RPC 2.0 and
exercises the protocol: initialize, tools/list, tools/call round trip
(capture -> search -> read -> update with CAS conflict), unknown methods and
notifications. These are protocol contract tests run against a temp vault;
they are not end-to-end tests inside installed harness clients.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EXECUTION_DIR = REPO_ROOT / "execution"


class McpServerMixin:
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self.tmp.name)
        self.execution = self.vault / "execution"
        self.execution.mkdir()
        for name in ("indexer.py", "search-fts.sh", "dedup.py", "store.py",
                     "mcp_server.py", "context.py", "assertion_tools.py", "assertions.py", "capture_review.py", "harness.py"):
            shutil.copy2(EXECUTION_DIR / name, self.execution / name)
        (self.vault / "brain" / "lessons").mkdir(parents=True)
        (self.vault / "INDEX.md").write_text("# Index\n")
        env = {**os.environ, "SECOND_BRAIN_DIR": str(self.vault),
               "SB_ACTOR": "test-harness", "SB_AGENT_CONTEXT": "primary"}
        self.proc = subprocess.Popen(
            [sys.executable, str(self.execution / "mcp_server.py")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, env=env)
        self.next_id = 0

    def tearDown(self):
        self.proc.terminate()
        self.proc.wait(timeout=10)
        for stream in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            try:
                stream.close()
            except Exception:
                pass
        self.tmp.cleanup()

    def send(self, message):
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()

    def request(self, method, params=None):
        self.next_id += 1
        req = {"jsonrpc": "2.0", "id": self.next_id, "method": method}
        if params is not None:
            req["params"] = params
        self.send(req)
        line = self.proc.stdout.readline()
        self.assertTrue(line, "server closed stdout without responding")
        response = json.loads(line)
        self.assertEqual(response.get("id"), self.next_id)
        return response

    def notify(self, method, params=None):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        self.send(msg)

    def call_tool(self, name, arguments=None):
        response = self.request("tools/call",
                                {"name": name, "arguments": arguments or {}})
        self.assertNotIn("error", response, json.dumps(response))
        result = response["result"]
        text = result["content"][0]["text"]
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            payload = text
        return payload, result.get("isError", False)


class ProtocolTests(McpServerMixin, unittest.TestCase):
    def test_ambiguous_read_returns_error_then_exact_path_recovers(self):
        for name in ("alpha", "beta"):
            p = self.vault / "brain" / "lessons" / (name + ".md")
            p.write_text("---\ntitle: Shared source\nwiki_key: shared-source\n---\n" + name)
        self.request("initialize", {"protocolVersion": "2025-06-18"})
        payload, error = self.call_tool("memory_read", {"path": "shared-source"})
        self.assertTrue(error)
        self.assertIn("ambiguous note", payload["error"])
        self.assertIn("brain/lessons/alpha.md", payload["error"])
        self.assertIn("brain/lessons/beta.md", payload["error"])
        payload, error = self.call_tool("memory_read", {"path": "brain/lessons/beta.md"})
        self.assertFalse(error)
        self.assertEqual(payload["path"], "brain/lessons/beta.md")
        self.assertTrue(payload["content"].endswith("beta"))

    def test_initialize_echoes_supported_client_protocol(self):
        for version in ("2025-06-18", "2025-03-26", "2024-11-05"):
            response = self.request("initialize", {
                "protocolVersion": version,
                "capabilities": {},
                "clientInfo": {"name": "contract-test", "version": "0"},
            })
            result = response["result"]
            self.assertEqual(result["protocolVersion"], version)
            self.assertEqual(result["serverInfo"]["name"], "secondbrain")
            self.assertIn("tools", result["capabilities"])
            self.tearDown()  # fresh server for the next version
            self.setUp()

    def test_initialize_negotiates_down_for_unsupported_version(self):
        response = self.request("initialize",
                                {"protocolVersion": "2999-01-01"})
        # Not a blind echo: the server answers with its newest supported
        # version so the client can decide whether it can continue.
        self.assertEqual(response["result"]["protocolVersion"], "2025-06-18")

    def test_initialize_defaults_version_when_client_sends_none(self):
        response = self.request("initialize", {"capabilities": {}})
        self.assertEqual(response["result"]["protocolVersion"], "2025-06-18")

    def test_request_before_initialize_rejected(self):
        response = self.request("tools/list")
        self.assertEqual(response["error"]["code"], -32600)
        self.assertIn("initialize", response["error"]["message"])
        response = self.request("tools/call",
                                {"name": "memory_search",
                                 "arguments": {"query": "x"}})
        self.assertEqual(response["error"]["code"], -32600)

    def test_double_initialize_rejected(self):
        self.request("initialize", {"protocolVersion": "2025-06-18"})
        response = self.request("initialize",
                                {"protocolVersion": "2025-06-18"})
        self.assertEqual(response["error"]["code"], -32600)

    def test_tools_list(self):
        self.request("initialize", {"protocolVersion": "2025-06-18"})
        response = self.request("tools/list")
        names = {t["name"] for t in response["result"]["tools"]}
        self.assertEqual(names, {"memory_search", "memory_read",
                                 "memory_capture", "memory_update",
                                 "memory_context", "assertion_subject", "assertion_put",
                                 "assertion_get", "assertion_retract", "assertion_validate", "assertion_evidence", "assertion_search", "capture_review_read", "capture_review_promote"})
        for tool in response["result"]["tools"]:
            self.assertIn("inputSchema", tool)

    def test_unknown_method_error(self):
        self.request("initialize", {"protocolVersion": "2025-06-18"})
        response = self.request("bogus/method")
        self.assertEqual(response["error"]["code"], -32601)

    def test_unknown_tool_error(self):
        self.request("initialize", {"protocolVersion": "2025-06-18"})
        response = self.request("tools/call", {"name": "nope", "arguments": {}})
        self.assertEqual(response["error"]["code"], -32602)

    def test_notification_gets_no_response(self):
        # If the notification wrongly got a response, the ping below would
        # read THAT response and its id would mismatch.
        self.request("initialize", {"protocolVersion": "2025-06-18"})
        self.notify("notifications/initialized")
        self.notify("ping")
        response = self.request("ping")
        self.assertEqual(response["result"], {})

    def test_parse_error(self):
        self.proc.stdin.write("not json\n")
        self.proc.stdin.flush()
        response = json.loads(self.proc.stdout.readline())
        self.assertEqual(response["error"]["code"], -32700)


class ToolRoundTripTests(McpServerMixin, unittest.TestCase):
    def test_unsafe_capture_metadata_tool_error_without_effects(self):
        self.request("initialize", {"protocolVersion": "2025-06-18"})
        before = {str(p.relative_to(self.vault)): p.read_bytes() for p in self.vault.rglob('*') if p.is_file()}
        payload, error = self.call_tool('memory_capture', {'type': 'note', 'slug': 'unsafe', 'title': 'Good', 'body': 'Body', 'tags': ['x\ntruth_state: superseded']})
        self.assertTrue(error)
        self.assertIn('error', payload)
        after = {str(p.relative_to(self.vault)): p.read_bytes() for p in self.vault.rglob('*') if p.is_file()}
        self.assertEqual(before, after)

    def test_corrupt_sidecar_written_status_not_tool_error(self):
        self.request("initialize", {"protocolVersion": "2025-06-18"})
        note = self.vault / 'brain/lessons/existing.md'
        note.write_text('Original')
        import hashlib
        revision = hashlib.sha256(note.read_bytes()).hexdigest()[:16]
        side = self.vault / '.secondbrain'; side.mkdir(exist_ok=True)
        (side / 'vault.fts5.db').write_bytes(b'CORRUPT')
        payload, is_error = self.call_tool('memory_update', {'path': 'brain/lessons/existing.md', 'expected_revision': revision, 'append': 'only once'})
        self.assertFalse(is_error, payload)
        self.assertEqual(payload['write_outcome'], {'canonical': 'written', 'revision_log': 'failed', 'retrieval': 'failed'})
        self.assertEqual(note.read_text().count('only once'), 1)
        payload, is_error = self.call_tool('memory_update', {'path': 'brain/lessons/existing.md', 'expected_revision': revision, 'append': 'only once'})
        self.assertTrue(is_error)
        self.assertEqual(note.read_text().count('only once'), 1)

    def test_capture_search_read_update_roundtrip(self):
        self.request("initialize", {"protocolVersion": "2025-06-18"})

        payload, is_error = self.call_tool("memory_capture", {
            "type": "lesson", "slug": "mcp-roundtrip",
            "title": "MCP roundtrip lesson",
            "body": "Captured over the MCP stdio transport.",
            "tags": ["mcp"], "actor": "codex",
        })
        self.assertFalse(is_error, json.dumps(payload))
        path = payload["path"]
        rev1 = payload["revision"]
        self.assertTrue((self.vault / path).is_file())

        payload, is_error = self.call_tool("memory_search",
                                           {"query": "roundtrip MCP"})
        self.assertFalse(is_error)
        self.assertTrue(any(h["path"] == path for h in payload),
                        json.dumps(payload))

        payload, is_error = self.call_tool("memory_read", {"path": path})
        self.assertFalse(is_error)
        self.assertEqual(payload["revision"], rev1)
        self.assertIn("Captured over the MCP stdio transport.", payload["content"])

        # Stale revision: conflict carrying the current revision.
        payload, is_error = self.call_tool("memory_update", {
            "path": path, "expected_revision": "deadbeefdeadbeef",
            "append": "stale write",
        })
        self.assertTrue(is_error)
        self.assertEqual(payload["current_revision"], rev1)
        self.assertNotIn("stale write", (self.vault / path).read_text())

        # Empty revision must be rejected, never treated as "skip the check".
        payload, is_error = self.call_tool("memory_update", {
            "path": path, "expected_revision": "", "append": "bypass attempt"})
        self.assertTrue(is_error)
        self.assertNotIn("bypass attempt", (self.vault / path).read_text())

        # Correct revision: succeeds and advances the revision.
        payload, is_error = self.call_tool("memory_update", {
            "path": path, "expected_revision": rev1,
            "append": "Confirmed from a second harness.", "actor": "hermes",
        })
        self.assertFalse(is_error, json.dumps(payload))
        self.assertNotEqual(payload["revision"], rev1)
        self.assertIn("second harness", (self.vault / path).read_text())

    def test_tool_failure_is_result_iserror_not_protocol_error(self):
        self.request("initialize", {"protocolVersion": "2025-06-18"})
        response = self.request("tools/call", {
            "name": "memory_read", "arguments": {"path": "missing-note"}})
        self.assertNotIn("error", response)
        result = response["result"]
        self.assertTrue(result["isError"])
        self.assertIn("no note found",
                      json.loads(result["content"][0]["text"])["error"])

    def test_capture_duplicate_title_returns_candidates(self):
        self.request("initialize", {"protocolVersion": "2025-06-18"})
        self.call_tool("memory_capture", {
            "type": "lesson", "slug": "dup-one",
            "title": "Duplicate title lesson", "body": "first"})
        payload, is_error = self.call_tool("memory_capture", {
            "type": "lesson", "slug": "dup-two",
            "title": "Duplicate title lesson", "body": "second"})
        self.assertTrue(is_error)
        self.assertEqual(payload["candidates"][0]["reason"], "same-title")

    def test_memory_context_tool_responds(self):
        self.request("initialize", {"protocolVersion": "2025-06-18"})
        # A context pack for a project with no capsule still returns a
        # well-formed tool result (content may note missing pieces).
        _payload, is_error = self.call_tool("memory_context",
                                            {"project": "nonexistent"})
        self.assertFalse(is_error)




class ExplicitMcpSwitchScopeTests(McpServerMixin, unittest.TestCase):
    """Automatic-hook switches are not an access lock on explicit MCP tools."""
    def setUp(self):
        from unittest.mock import patch
        self.switch = patch.dict(os.environ, {"SB_HOOKS": "0", "SB_CAPTURE": "0"})
        self.switch.start()
        super().setUp()

    def tearDown(self):
        try:
            super().tearDown()
        finally:
            self.switch.stop()

    def test_explicit_mcp_capture_and_search_remain_available(self):
        d = self.vault / ".secondbrain"
        d.mkdir(exist_ok=True)
        (d / "harness.json").write_text(json.dumps({"hooks": False, "capture": False}))
        self.request("initialize", {"protocolVersion": "2025-06-18"})
        note, error = self.call_tool("memory_capture", {"type": "lesson", "slug": "explicit-mcp",
                                                       "title": "Explicit MCP capture",
                                                       "body": "A deliberate memory tool call remains available."})
        self.assertFalse(error)
        self.assertTrue((self.vault / note["path"]).exists())
        hits, error = self.call_tool("memory_search", {"query": "Explicit MCP capture"})
        self.assertFalse(error)
        self.assertIn(note["path"], [row["path"] for row in hits])


if __name__ == "__main__":
    unittest.main()
