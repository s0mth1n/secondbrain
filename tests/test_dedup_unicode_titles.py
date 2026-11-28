"""Unicode hard-title keys avoid false capture refusals, not identity inference."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import dedup
import store


class DedupUnicodeTitleTests(unittest.TestCase):
    def test_indexed_and_fallback_distinguish_scripts_and_canonical_accents(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); p = root / 'brain/notes/a.md'; p.parent.mkdir(parents=True)
            p.write_text('---\ntitle: 東京\n---\nFirst city')
            other = root / 'brain/notes/b.md'; other.write_text('---\ntitle: Café\n---\nDrink')
            db = root / '.secondbrain/vault.fts5.db'
            for indexed in (False, True):
                if indexed:
                    subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', tmp],
                                   check=True, capture_output=True)
                def hard(title):
                    return dedup.find_duplicates(title, db_path=str(db), vault=tmp)['hard']
                with self.subTest(indexed=indexed):
                    self.assertEqual(hard('大阪'), [])
                    self.assertEqual(hard('हिंदी भाषा'), [])
                    self.assertEqual([x['path'] for x in hard('東京')], ['brain/notes/a.md'])
                    self.assertEqual([x['path'] for x in hard('Cafe\u0301')], ['brain/notes/b.md'])
                    self.assertEqual(hard('Caf'), [])
                    self.assertEqual(hard('Cafe'), [])
                    self.assertEqual(dedup.find_duplicates('東京', db_path=str(db), vault=tmp,
                                                         exclude_path='brain/notes/a.md')['hard'], [])

    def test_actual_capture_distinct_unicode_allowed_same_title_refused_even_stale_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = store.create_note(tmp, 'note', 'tokyo', title='東京', body='Reviewed Tokyo text')
            with mock.patch.object(store, '_fts_upsert', return_value=None):
                second = store.create_note(tmp, 'note', 'osaka', title='大阪', body='Reviewed Osaka text')
                self.assertNotEqual(first['path'], second['path'])
                with self.assertRaises(store.DuplicateError):
                    store.create_note(tmp, 'note', 'osaka-again', title='大阪', body='Duplicate')
                third = store.create_note(tmp, 'note', 'drink', title='Café', body='Drink')
                with self.assertRaises(store.DuplicateError):
                    store.create_note(tmp, 'note', 'drink-again', title='Cafe\u0301', body='Duplicate')
            self.assertEqual(len(list((Path(tmp) / 'brain/notes').glob('*.md'))), 3)

    def test_lexical_limits_ascii_and_symbol_collision_policy_unchanged(self):
        self.assertEqual(dedup.normalize_title('Deploy: Rust_v2!'), 'deploy rust v2')
        self.assertEqual(dedup.normalize_title('हिंदी भाषा'), 'हिंदी भाषा')
        self.assertNotEqual(dedup.normalize_title('का'), dedup.normalize_title('क'))
        self.assertNotEqual(dedup.normalize_title('Ｒｕｓｔ'), dedup.normalize_title('Rust'))
        # Unlike warning-only conflicts audit, do not silently relax the existing
        # empty-key collision guard in the capture write path.
        self.assertEqual(dedup.normalize_title('!!!'), dedup.normalize_title('???'))


if __name__ == '__main__':
    unittest.main()
