"""Closing-bracket filename catalog links preserve navigation and graph identity."""
import importlib.util
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import unquote

EXEC = Path(__file__).resolve().parents[1] / 'execution'
spec = importlib.util.spec_from_file_location('catalog_closing_compile', EXEC / 'compile-index.py')
compiler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compiler)


class CatalogClosingBracketTests(unittest.TestCase):
    def test_existing_closing_bracket_filename_has_exact_catalog_edge(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            notes = root / 'brain/notes'
            notes.mkdir(parents=True)
            names = ['a]b', 'w\\]x', 'a]]b', '[bracket](x)%41é', 'a|b', 'a#b', 'a|#b']
            for i, name in enumerate(names):
                (notes / (name + '.md')).write_text('---\ntitle: Target' + str(i) + '\n---\nBody')
            (notes / 'ordinary.md').write_text('---\ntitle: Ordinary\n---\nBody')
            before = {p: p.read_bytes() for p in notes.glob('*.md')}
            catalog = compiler.compile_boot_index(tmp)
            urls = re.findall(r'\]\((brain/[^)]+)\): ', catalog)
            self.assertEqual({unquote(url) for url in urls}, {'brain/notes/' + name + '.md' for name in names})
            self.assertIn('- [[ordinary]]: Ordinary\n', catalog)
            for url in urls:
                self.assertIn((root / unquote(url)).read_bytes(), before.values())
            (root / 'BOOT_INDEX.md').write_text(catalog)
            result = subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', tmp], capture_output=True, text=True, timeout=8)
            self.assertEqual(result.returncode, 0, result.stderr)
            with sqlite3.connect(root / '.secondbrain/vault.fts5.db') as conn:
                edges = set(conn.execute("SELECT target_path FROM edges WHERE source_path='BOOT_INDEX.md'"))
            self.assertEqual(edges, {('brain/notes/' + name + '.md',) for name in names + ['ordinary']})
            for p, data in before.items():
                self.assertEqual(p.read_bytes(), data)


if __name__ == '__main__':
    unittest.main()
