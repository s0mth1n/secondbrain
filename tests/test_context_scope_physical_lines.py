"""Only physical LF starts a scope field; old derived parser values expire."""
import hashlib
import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

E = Path(__file__).resolve().parents[1] / 'execution'

def load(name):
    spec = importlib.util.spec_from_file_location('physical_scope_' + name, E / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

ctx = load('context')
idx = load('indexer')

class PhysicalScopeTests(unittest.TestCase):
    def query(self, root, db):
        with patch.multiple(ctx, VAULT_DIR=root, BRAIN_DIR=str(root / 'brain'), DB_PATH=str(db)):
            return ctx.get_scoped_knowledge('aster', max_items=20)

    def test_actual_fallback_and_index_refuse_separator_created_fields(self):
        for sep in ('\v', '\f', '\x1c', '\x1d', '\x1e', '\x85', '\u2028', '\u2029'):
            with self.subTest(sep=repr(sep)), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                path = root / 'brain/notes/neutral.md'
                path.parent.mkdir(parents=True)
                path.write_text('---\ntitle: Neutral\ndescription: prefix' + sep + 'scope: aster\n---\nBody')
                db = root / '.secondbrain/vault.fts5.db'
                self.assertEqual(self.query(root, db), ([], []))
                db.parent.mkdir()
                with sqlite3.connect(db) as conn:
                    idx.init_db(conn)
                    idx.upsert_note(conn, str(path), str(root), {})
                self.assertEqual(self.query(root, db), ([], []))
                path.write_text('---\ntitle: Neutral\nscope: aster\n---\nBody')
                with sqlite3.connect(db) as conn:
                    idx.upsert_note(conn, str(path), str(root), {})
                self.assertEqual(len(self.query(root, db)[0]), 1)
                path.write_text('---\ntitle: Neutral\ndescription: prefix' + sep + 'scope: aster\n---\nChanged')
                self.assertEqual(self.query(root, db), ([], []))

    def test_old_materialized_scope_rejected_by_reader_upsert_and_rebuild(self):
        for operation in ('reader', 'upsert', 'rebuild'):
            with self.subTest(operation=operation), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                path = root / 'brain/notes/neutral.md'
                path.parent.mkdir(parents=True)
                raw = '---\ntitle: Neutral\ndescription: text\vscope: aster\n---\nBody'
                path.write_text(raw)
                db = root / '.secondbrain/vault.fts5.db'
                db.parent.mkdir()
                with sqlite3.connect(db) as conn:
                    idx.init_db(conn)
                    idx.upsert_note(conn, str(path), str(root), {})
                    conn.execute('UPDATE startup_scopes SET scope=?,parser_version=1', ('aster',))
                before = path.read_bytes()
                if operation == 'upsert':
                    with sqlite3.connect(db) as conn:
                        idx.upsert_note(conn, str(path), str(root), {})
                elif operation == 'rebuild':
                    idx.rebuild_index(str(root), str(db))
                self.assertEqual(self.query(root, db), ([], []))
                self.assertEqual(path.read_bytes(), before)
                with sqlite3.connect(db) as conn:
                    version, scope = conn.execute('SELECT parser_version,scope FROM startup_scopes').fetchone()
                self.assertEqual((version, scope), (1, 'aster') if operation == 'reader' else (2, ''))

if __name__ == '__main__':
    unittest.main()
