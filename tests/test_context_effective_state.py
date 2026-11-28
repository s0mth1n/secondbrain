"""Startup status/stale scalars follow the indexer's effective last field."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


def load_context(root):
    spec = importlib.util.spec_from_file_location('effective_state_context', EXEC / 'context.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.VAULT_DIR = root
    mod.BRAIN_DIR = str(root / 'brain')
    mod.DB_PATH = str(root / '.secondbrain/vault.fts5.db')
    return mod


class ContextEffectiveStateTests(unittest.TestCase):
    def test_actual_fallback_uses_last_state_and_stale(self):
        cases = [('active', 'superseded', False), ('superseded', 'active', True),
                 ('active', 'deprecated', None), ('superseded', '', True)]
        for first, last, active_expected in cases:
            with self.subTest(first=first, last=last), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                p = root / 'brain/notes/n.md'
                p.parent.mkdir(parents=True)
                p.write_text('---\ntitle: Aster\nscope: aster\ntruth_state: ' + first + '\ntruth_state: ' + last + '\nstale_after: 2000-01-01\nstale_after: 2099-01-01\n---\nBody')
                active, old = load_context(root).get_scoped_knowledge('aster', max_items=20)
                if active_expected is None:
                    self.assertEqual(active + old, [])
                else:
                    rows = active if active_expected else old
                    self.assertEqual(len(rows), 1)
                    self.assertEqual(rows[0]['truth_state'], last)
                    self.assertEqual(rows[0]['stale_after'], '2099-01-01')
                    self.assertEqual(old if active_expected else active, [])

    def test_real_indexed_changed_source_refuses_last_deprecated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root / 'brain/notes/n.md'
            p.parent.mkdir(parents=True)
            p.write_text('---\ntitle: Aster\ntruth_state: active\n---\nBefore')
            subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', tmp], check=True, capture_output=True)
            p.write_text('---\ntitle: Aster\ntruth_state: active\ntruth_state: deprecated\n---\nAfter')
            mod = load_context(root)
            self.assertEqual(mod.get_scoped_knowledge('aster', max_items=20), ([], []))
            changed = mod._changed_startup_note(p.read_text(), 'brain/notes/n.md', ('aster', 'aster'))
            self.assertEqual(changed['truth_state'], 'deprecated')
            p.write_text('---\ntitle: Aster\ntruth_state: active\ntruth_state: superseded\nstale_after: first\nstale_after:\n---\nAfter')
            active, old = mod.get_scoped_knowledge('aster', max_items=20)
            self.assertEqual(active, [])
            self.assertEqual(old[0]['stale_after'], '')


if __name__ == '__main__':
    unittest.main()
