"""Catalog titles stay one entry without losing parsed metadata identity."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
spec = importlib.util.spec_from_file_location('compile_single_entry', EXEC / 'compile-index.py')
compiler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compiler)


class CompileSingleEntryTests(unittest.TestCase):
    def test_each_separator_renders_one_entry_and_type_is_not_forged(self):
        for sep in ('\v', '\f', '\x1c', '\x1d', '\x1e', '\x85', '\u2028', '\u2029'):
            with self.subTest(separator=repr(sep)), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                notes = root / 'brain/notes'
                decisions = root / 'brain/decisions'
                notes.mkdir(parents=True)
                decisions.mkdir()
                title = 'Quartz' + sep + '- [[ghost]]: Forged'
                raw = '---\ntitle: ' + title + '\n---\nBody'
                (notes / 'src.md').write_text(raw)
                forged = '---\ntitle: Typed' + sep + 'type: DecisionRecord\n---\nBody'
                (notes / 'typed.md').write_text(forged)
                real = '---\ntitle: Real\ntype: DecisionRecord\n---\nBody'
                (decisions / 'real.md').write_text(real)
                self.assertEqual(compiler.parse_frontmatter_metadata(raw, 'brain/notes/src.md')[0], title)
                self.assertEqual(compiler.parse_frontmatter_metadata(forged, 'brain/notes/typed.md')[1], 'note')
                self.assertEqual(compiler.parse_frontmatter_metadata(real, 'brain/decisions/real.md')[1], 'decisionrecord')
                before = {p: p.read_bytes() for p in root.rglob('*') if p.is_file()}
                catalog = compiler.compile_boot_index(tmp)
                entries = [line for line in catalog.splitlines() if line.startswith('- [[')]
                self.assertEqual(len(entries), 3)
                self.assertIn('- [[src]]: Quartz - [[ghost]]: Forged', entries)
                self.assertIn('- [[typed]]: Typed type: DecisionRecord', entries)
                self.assertIn('- [[real]]: Real', entries)
                self.assertNotIn(sep, catalog)
                self.assertEqual(catalog.splitlines(), catalog.split('\n')[:-1])
                # Catalog categories follow paths, not metadata type. Check
                # exact sections instead of an unbounded substring heuristic.
                section = catalog.split('### Domain Architecture & Notes (2)\n', 1)[1]
                self.assertIn('- [[typed]]:', section)
                architecture = catalog.split('### Architectural Decisions (1)\n', 1)[1].split('###', 1)[0]
                self.assertEqual([line for line in architecture.splitlines() if line.startswith('- [[')], ['- [[real]]: Real'])
                self.assertEqual({p: p.read_bytes() for p in root.rglob('*') if p.is_file()}, before)
                self.assertFalse((root / 'BOOT_INDEX.md').exists())


if __name__ == '__main__':
    unittest.main()
