"""Search retries uninitialized derived tables, not corrupt existing data."""
import json
import os
from pathlib import Path
import select
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class SearchInitTests(unittest.TestCase):
    def seed(self, root):
        for rel, text in [('brain/a/shared.md', 'Body'), ('brain/b/shared.md', 'Body'), ('brain/source.md', 'recoverabletoken [[shared]]')]:
            p = root / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)

    def search(self, root):
        return subprocess.run(['bash', str(EXEC / 'search-fts.sh'), 'recoverabletoken', '--format', 'json', '--no-log'], env=dict(os.environ, SECOND_BRAIN_DIR=str(root)), capture_output=True, text=True, timeout=5)

    def test_failed_initial_build_retries_and_recovers_after_qualification(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.seed(root)
            for _ in range(2):
                p = self.search(root)
                self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
                self.assertIn('Ambiguous link', p.stderr)
                self.assertNotIn('no such table', p.stderr)
            source = root / 'brain/source.md'; source.write_text(source.read_text().replace('[[shared]]', '[[brain/a/shared.md]]'))
            p = self.search(root)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertTrue(json.loads(p.stdout))
            again = self.search(root)
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertNotIn('Building now', again.stderr)

    def test_history_only_db_preserved_corrupt_db_not_rebuilt(self):
        for shape in ['history', 'corrupt']:
            with self.subTest(shape=shape), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); self.seed(root); side = root / '.secondbrain'; side.mkdir(); db = side / 'vault.fts5.db'
                source = root / 'brain/source.md'; source.write_text('recoverabletoken')
                if shape == 'history':
                    with sqlite3.connect(db) as c:
                        c.execute('CREATE TABLE revisions(value TEXT)'); c.execute("INSERT INTO revisions VALUES('keep')")
                    p = self.search(root)
                    self.assertEqual(p.returncode, 0, p.stderr)
                    with sqlite3.connect(db) as c: self.assertEqual(c.execute('SELECT value FROM revisions').fetchall(), [('keep',)])
                else:
                    db.write_bytes(b'CORRUPT KEEP')
                    p = self.search(root)
                    self.assertEqual(p.returncode, 3, p.stderr)
                    self.assertIn('readiness check failed', p.stderr)
                    self.assertNotIn('Building now', p.stderr)
                    self.assertEqual(db.read_bytes(), b'CORRUPT KEEP')

    def test_actual_mcp_same_server_recovers_after_failed_first_search(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.seed(root)
            proc = subprocess.Popen([sys.executable, str(EXEC / 'mcp_server.py')], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=dict(os.environ, SECOND_BRAIN_DIR=temp))
            def call(obj, response=True):
                proc.stdin.write(json.dumps(obj) + '\n'); proc.stdin.flush()
                if response:
                    self.assertTrue(select.select([proc.stdout], [], [], 5)[0], 'MCP response timeout')
                    return json.loads(proc.stdout.readline())
            try:
                call({'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2024-11-05','capabilities':{},'clientInfo':{'name':'test','version':'1'}}})
                call({'jsonrpc':'2.0','method':'notifications/initialized'}, False)
                for ident in [2, 3]:
                    row = call({'jsonrpc':'2.0','id':ident,'method':'tools/call','params':{'name':'memory_search','arguments':{'query':'recoverabletoken'}}})
                    self.assertTrue(row['result']['isError'])
                    self.assertIn('Ambiguous link', row['result']['content'][0]['text'])
                source = root / 'brain/source.md'; source.write_text('recoverabletoken [[brain/a/shared.md]]')
                row = call({'jsonrpc':'2.0','id':4,'method':'tools/call','params':{'name':'memory_search','arguments':{'query':'recoverabletoken'}}})
                self.assertFalse(row['result'].get('isError', False), row)
                self.assertTrue(json.loads(row['result']['content'][0]['text']))
                read = call({'jsonrpc':'2.0','id':5,'method':'tools/call','params':{'name':'memory_read','arguments':{'path':'brain/source.md'}}})
                self.assertFalse(read['result'].get('isError', False))
            finally:
                proc.terminate(); proc.communicate(timeout=3)


if __name__ == '__main__': unittest.main()
