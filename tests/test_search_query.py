"""Machine search query operands are data, never shell option selectors."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class SearchQueryTests(unittest.TestCase):
    def seed(self, root):
        (root / 'brain').mkdir()
        (root / 'brain/source.md').write_text('---\ntitle: Flag queries\n---\nhelp vault strict log access query ordinarytoken')
        p = subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', str(root)], capture_output=True, text=True, timeout=4)
        self.assertEqual(p.returncode, 0, p.stderr)
        with sqlite3.connect(root / '.secondbrain/vault.fts5.db') as c:
            c.execute('CREATE TABLE access_log(id INTEGER PRIMARY KEY,path TEXT,query TEXT,ts REAL)')
            c.execute("INSERT INTO access_log VALUES(1,'sentinel',NULL,0)")

    def test_cli_literal_options_and_regular_positional_compatibility(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.seed(root); env = dict(os.environ, SECOND_BRAIN_DIR=temp)
            for query in ['--help', '--vault', '--strict', '--log-access', '--query', 'ordinarytoken']:
                with self.subTest(query=query):
                    p = subprocess.run(['bash', str(EXEC / 'search-fts.sh'), '--query', query, '--format', 'json'], env=env, capture_output=True, text=True, timeout=4)
                    self.assertEqual(p.returncode, 0, p.stderr)
                    self.assertIsInstance(json.loads(p.stdout), list)
                    self.assertNotIn('Usage:', p.stdout)
                    self.assertNotIn('Building now', p.stderr)
            positional = subprocess.run(['bash', str(EXEC / 'search-fts.sh'), 'ordinarytoken', '--format', 'json'], env=env, capture_output=True, text=True, timeout=4)
            literal = subprocess.run(['bash', str(EXEC / 'search-fts.sh'), '--query', 'ordinarytoken', '--format', 'json'], env=env, capture_output=True, text=True, timeout=4)
            self.assertEqual(json.loads(positional.stdout), json.loads(literal.stdout))
            missing = subprocess.run(['bash', str(EXEC / 'search-fts.sh'), '--query'], env=env, capture_output=True, text=True, timeout=4)
            self.assertEqual(missing.returncode, 2)
            self.assertIn('requires one value', missing.stderr)
            with sqlite3.connect(root / '.secondbrain/vault.fts5.db') as c:
                exists = c.execute("SELECT count(*) FROM sqlite_master WHERE name='access_log'").fetchone()[0]
                self.assertEqual(exists, 1)
                self.assertEqual(c.execute('SELECT path FROM access_log').fetchall(), [('sentinel',)])

    def test_mcp_flag_queries_are_json_search_results_not_usage_or_routing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); self.seed(root)
            requests = [{'jsonrpc':'2.0','id':1,'method':'initialize','params':{'protocolVersion':'2024-11-05','capabilities':{},'clientInfo':{'name':'test','version':'1'}}}, {'jsonrpc':'2.0','method':'notifications/initialized'}]
            for ident, query in enumerate(['--help', '--vault', '--strict', '--log-access'], 2):
                requests.append({'jsonrpc':'2.0','id':ident,'method':'tools/call','params':{'name':'memory_search','arguments':{'query':query}}})
            p = subprocess.run([sys.executable, str(EXEC / 'mcp_server.py')], input='\n'.join(map(json.dumps, requests)) + '\n', env=dict(os.environ, SECOND_BRAIN_DIR=temp), capture_output=True, text=True, timeout=6)
            self.assertEqual(p.returncode, 0, p.stderr)
            for row in map(json.loads, p.stdout.splitlines()):
                if row.get('id', 0) > 1:
                    self.assertFalse(row['result'].get('isError', False), row)
                    self.assertIsInstance(json.loads(row['result']['content'][0]['text']), list)


if __name__ == '__main__': unittest.main()
