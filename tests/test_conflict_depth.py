"""Iterative DFS preserves legacy witnesses without recursion-depth failures."""
import importlib.util
import json
from pathlib import Path
import random
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
spec = importlib.util.spec_from_file_location('deep_conflicts', EXEC / 'conflicts.py')
conflicts = importlib.util.module_from_spec(spec); spec.loader.exec_module(conflicts)


def recursive_reference(edges):
    cycles = []; colors = {}; stack = []
    def dfs(node):
        colors[node] = 1; stack.append(node)
        for nxt in edges.get(node, ()):
            state = colors.get(nxt, 0)
            if state == 1: cycles.append(stack[stack.index(nxt):] + [nxt])
            elif state == 0: dfs(nxt)
        stack.pop(); colors[node] = 2
    for node in list(edges):
        if colors.get(node, 0) == 0: dfs(node)
    return cycles


class ConflictDepthTests(unittest.TestCase):
    def test_exact_legacy_differential_on_small_ordered_graphs(self):
        rng = random.Random(4451)
        for n in range(1, 15):
            for trial in range(20):
                edges = {str(i): [str(j) for j in range(n + 1) if rng.random() < .2] for i in range(n)}
                self.assertEqual(conflicts.find_supersession_cycles(edges), recursive_reference(edges), (n, trial))
        # Actual audit builds set neighbors. Preserve their supplied iteration
        # order too, not a new cycle ordering contract or exhaustive cycle claim.
        edges = {'a': {'a', 'b', 'c'}, 'b': {'c'}, 'c': {'a'}, 'd': {'e'}, 'e': {'d'}}
        self.assertEqual(conflicts.find_supersession_cycles(edges), recursive_reference(edges))

    def test_deep_acyclic_and_backedge_witness(self):
        edges = {str(i): [str(i + 1)] for i in range(5000)}
        self.assertEqual(conflicts.find_supersession_cycles(edges), [])
        edges['5000'] = ['3000']
        cycles = conflicts.find_supersession_cycles(edges)
        self.assertEqual(len(cycles), 1)
        self.assertEqual(cycles[0], [str(i) for i in range(3000, 5001)] + ['3000'])
        self.assertEqual(conflicts.find_supersession_cycles({'self': ['self'], 'x': ['y'], 'y': ['x']}), [['self', 'self'], ['x', 'y', 'x']])

    def test_actual_cli_deep_clean_then_cycle_exit_codes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); side = root / '.secondbrain'; side.mkdir(); db = side / 'vault.fts5.db'
            with sqlite3.connect(db) as c:
                c.executescript('CREATE TABLE nodes(path TEXT,title TEXT,truth_state TEXT); CREATE TABLE edges(source_path TEXT,target_path TEXT,rel TEXT);')
                c.executemany('INSERT INTO nodes VALUES(?,?,?)', [('brain/' + str(i) + '.md', 'Title ' + str(i), 'superseded' if i else 'active') for i in range(1501)])
                c.executemany('INSERT INTO edges VALUES(?,?,?)', [('brain/' + str(i) + '.md', 'brain/' + str(i + 1) + '.md', 'supersedes') for i in range(1500)])
            before = db.read_bytes()
            cmd = [sys.executable, str(EXEC / 'conflicts.py'), '--vault', temp, '--json']
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)['errors'], [])
            self.assertEqual(db.read_bytes(), before)
            with sqlite3.connect(db) as c: c.execute("INSERT INTO edges VALUES('brain/1500.md','brain/0.md','supersedes')")
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertEqual(len(json.loads(result.stdout)['errors']), 1)
            self.assertNotIn('RecursionError', result.stderr)


if __name__ == '__main__': unittest.main()
