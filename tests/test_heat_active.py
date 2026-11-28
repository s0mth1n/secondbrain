"""COLD telemetry uses the same explicit active-state scope as active search."""
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
spec = importlib.util.spec_from_file_location('active_heat', EXEC / 'heat.py')
heat = importlib.util.module_from_spec(spec); spec.loader.exec_module(heat)


class HeatActiveTests(unittest.TestCase):
    def test_active_eligibility_before_limit_hot_history_unchanged_readonly(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); side = root / '.secondbrain'; side.mkdir(); db = side / 'vault.fts5.db'
            with sqlite3.connect(db) as c:
                c.executescript('CREATE TABLE access_log(path TEXT,ts REAL); CREATE TABLE nodes(path TEXT,title TEXT,truth_state TEXT,plane TEXT,mtime REAL);')
                states = ['deprecated', 'superseded', 'custom', 'active', 'current', '', None]
                expected = []
                for i, state in enumerate(states):
                    path = 'brain/notes/state' + str(i) + '.md'
                    c.execute('INSERT INTO nodes VALUES(?,?,?,?,?)', (path, str(state), state, 'institutional', i))
                    if i >= 3: expected.append(path)
                for name in ('README.md', 'readme.md', 'ReadMe.md'):
                    c.execute('INSERT INTO nodes VALUES(?,?,?,?,?)', ('brain/' + name, name, 'active', 'institutional', -10))
                for path in ('brain/myreadme.md', 'brain/nested/notreadme.md'):
                    c.execute('INSERT INTO nodes VALUES(?,?,?,?,?)', (path, path, 'active', 'institutional', 100))
                    expected.append(path)
                c.execute('INSERT INTO nodes VALUES(?,?,?,?,?)', ('context/noninstitutional.md', 'Other', 'active', 'procedural', -10))
                c.execute('INSERT INTO access_log VALUES(?,?)', ('brain/notes/state0.md', time.time()))
            before = db.read_bytes()
            total, hot, cold = heat.report(str(db), 30, 3)
            self.assertEqual([r['path'] for r in cold], expected[:3])
            self.assertEqual(total, 1)
            self.assertEqual([r['truth_state'] for r in hot], ['deprecated'])
            self.assertEqual(before, db.read_bytes())
            proc = subprocess.run([sys.executable, str(EXEC / 'heat.py'), '--vault', temp, '--json', '--limit', '10'], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual([r['path'] for r in json.loads(proc.stdout)['cold']], expected)
            self.assertEqual(before, db.read_bytes())
            self.assertFalse(Path(str(db) + '-wal').exists())

    def test_no_log_and_history_only_behavior_unchanged(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / 'db'
            with sqlite3.connect(db) as c: c.execute('CREATE TABLE nodes(path TEXT)')
            self.assertEqual(heat.report(str(db), 30, 10), (0, [], []))
            with sqlite3.connect(db) as c:
                c.execute('DROP TABLE nodes'); c.execute('CREATE TABLE access_log(path TEXT,ts REAL)')
            # Restored history needs an explicit rebuild. Do not manufacture
            # an empty successful active report from absent derived nodes.
            with self.assertRaises(sqlite3.OperationalError): heat.report(str(db), 30, 10)


if __name__ == '__main__': unittest.main()
