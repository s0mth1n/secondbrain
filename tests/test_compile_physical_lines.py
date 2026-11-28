"""Boot catalog metadata respects physical LF fields, not scalar separators."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
spec = importlib.util.spec_from_file_location('compile_physical', EXEC / 'compile-index.py')
compile_index = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compile_index)
SEPARATORS = ('\v', '\f', '\x1c', '\x1d', '\x1e', '\x85', '\u2028', '\u2029')


class CompilePhysicalLineTests(unittest.TestCase):
    def test_scalar_separators_do_not_create_metadata(self):
        for sep in SEPARATORS:
            for suffix in ('truth_state: superseded', 'type: DecisionRecord', 'tags: [aster]', 'title: Zircon'):
                with self.subTest(separator=repr(sep), suffix=suffix):
                    title = 'Quartz' + sep + suffix
                    raw = '---\ntitle: ' + title + '\n---\nBody'
                    self.assertEqual(compile_index.parse_frontmatter_metadata(raw, 'brain/notes/n.md'), (title, 'note', 'current', []))
            with self.subTest(control=repr(sep)):
                title = 'Quartz' + sep + 'tail'
                raw = '---\ntitle: Earlier\ntitle: ' + title + '\ntype: DecisionRecord\ntruth_state: superseded\ntags: [aster, other]\n---\nBody'
                self.assertEqual(compile_index.parse_frontmatter_metadata(raw, 'brain/notes/n.md'), (title, 'decisionrecord', 'superseded', ['aster', 'other']))

    def test_real_catalog_counts_only_physical_truth_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            notes = Path(tmp) / 'brain/notes'
            notes.mkdir(parents=True)
            (notes / 'source.md').write_text('---\ntitle: Quartz\u2028truth_state: superseded\n---\nBody')
            (notes / 'old.md').write_text('---\ntitle: Old\ntruth_state: superseded\n---\nBody')
            originals = {p: p.read_bytes() for p in notes.glob('*.md')}
            catalog = compile_index.compile_boot_index(tmp)
            self.assertIn('**Total Records**: 2 | **Current**: 1 | **Superseded**: 1', catalog)
            self.assertIn('- [[source]]: Quartz truth_state: superseded\n', catalog)
            self.assertIn('- [[old]]: Old (SUPERSEDED)', catalog)
            self.assertNotIn('Quartz (SUPERSEDED)', catalog)
            for p, original in originals.items():
                self.assertEqual(p.read_bytes(), original)
            self.assertFalse((Path(tmp) / 'BOOT_INDEX.md').exists())


if __name__ == '__main__':
    unittest.main()
