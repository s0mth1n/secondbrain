"""Startup title fields keep complete effective physical-LF title identities."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


def context_for(root):
    spec = importlib.util.spec_from_file_location('startup_complete_title', EXEC / 'context.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.VAULT_DIR = root
    mod.BRAIN_DIR = str(root / 'brain')
    mod.DB_PATH = str(root / '.secondbrain/vault.fts5.db')
    return mod


class ContextCompleteTitleTests(unittest.TestCase):
    def test_actual_fallback_title_does_not_steal_nested_or_next_field(self):
        cases = [('title: "A\'s Quartz plan"', "A's Quartz plan"),
                 ('title: First\ntitle: Final quartz', 'Final quartz'),
                 ('title:\ntruth_state: active', ''),
                 ('metadata:\n  title: Wrong\ntitle: Right quartz', 'Right quartz'),
                 ('metadata:\n  title: Wrong', 'n.md')]
        cases += [('title: Quartz' + sep + 'title: Zircon', 'Quartz' + sep + 'title: Zircon')
                  for sep in ('\v', '\f', '\x1c', '\x1d', '\x1e', '\x85', '\u2028', '\u2029')]
        for fields, expected in cases:
            with self.subTest(fields=fields), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                p = root / 'brain/notes/n.md'
                p.parent.mkdir(parents=True)
                p.write_text('---\n' + fields + '\nscope: aster\n---\nBody')
                active, old = context_for(root).get_scoped_knowledge('aster', max_items=20)
                self.assertEqual(old, [])
                self.assertEqual(len(active), 1)
                self.assertEqual(active[0]['title'], expected)

    def test_changed_source_uses_last_title_and_preserves_project_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p = root / 'brain/notes/n.md'
            p.parent.mkdir(parents=True)
            p.write_text('---\ntitle: Aster old\n---\nBefore')
            subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', tmp], check=True, capture_output=True)
            current = '---\ntitle: Earlier\ntitle: "Aster\'s Quartz plan"\n---\nAfter'
            p.write_text(current)
            mod = context_for(root)
            active, old = mod.get_scoped_knowledge('aster', max_items=20)
            self.assertEqual(old, [])
            self.assertEqual(len(active), 1)
            self.assertEqual(active[0]['title'], "Aster's Quartz plan")
            self.assertEqual(active[0]['excerpt'], 'After')
            changed = mod._changed_startup_note(current, 'brain/notes/n.md', ('aster', 'aster'))
            self.assertIsNotNone(changed)
            self.assertEqual(changed['title'], "Aster's Quartz plan")


if __name__ == '__main__':
    unittest.main()
