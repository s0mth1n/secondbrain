"""Unicode lexical advisory terms, never a duplicate decision or quality score."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import dedup


class DedupUnicodeSimilarityTests(unittest.TestCase):
    def test_unicode_terms_keep_marks_canonical_form_order_and_existing_caps(self):
        self.assertEqual(dedup.significant_terms('हिंदी संग्रह योजना'), ['हिंदी', 'संग्रह', 'योजना'])
        self.assertEqual(dedup.significant_terms('東京計画 新規記録'), ['東京計画', '新規記録'])
        self.assertEqual(dedup.significant_terms('Cafe\u0301 CAFÉ café'), ['café'])
        self.assertEqual(dedup.significant_terms('Rust_plan C++ SQL foo bar'), ['rust', 'plan'])
        self.assertEqual(dedup.significant_terms(' '.join('term' + str(i) for i in range(12))),
                         ['term' + str(i) for i in range(8)])
        self.assertEqual(dedup.significant_terms('tiny longword', 1), ['tiny'])

    def test_real_index_advisory_non_ascii_curated_exclude_and_hard_decisions_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel, title in [('brain/notes/a.md', 'हिंदी संग्रह'), ('context/procedure.md', 'हिंदी अन्य'),
                               ('brain/notes/b.md', '東京計画 既存記録')]:
                p = root / rel; p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text('---\ntitle: ' + title + '\n---\nRecorded related material')
            subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', tmp], check=True, capture_output=True)
            db = root / '.secondbrain/vault.fts5.db'; before = db.read_bytes()
            for title, want in [('हिंदी नया लेख', 'brain/notes/a.md'), ('東京計画 新規記録', 'brain/notes/b.md')]:
                result = dedup.find_duplicates(title, db_path=str(db), vault=tmp)
                self.assertEqual(result['hard'], [])
                self.assertEqual([r['path'] for r in result['similar']], [want])
                self.assertEqual(result['similar'][0]['reason'], 'similar-content')
                self.assertEqual(result['similar'][0]['rank'], 1)
                self.assertEqual(dedup.find_duplicates(title, db_path=str(db), vault=tmp,
                                                       exclude_path=want)['similar'], [])
            exact = dedup.find_duplicates('हिंदी संग्रह', db_path=str(db), vault=tmp)
            self.assertEqual([r['path'] for r in exact['hard']], ['brain/notes/a.md'])
            self.assertEqual(exact['similar'], [])
            self.assertEqual(db.read_bytes(), before)
            # Without an index, similarity remains unavailable, not fabricated.
            missing = dedup.find_duplicates('हिंदी नया लेख', db_path=str(root / 'missing.db'), vault=tmp)
            self.assertEqual(missing, {'hard': [], 'similar': []})


if __name__ == '__main__':
    unittest.main()
