"""An explicit empty target type must not become an inferred decision."""
import importlib.util
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(EXEC))
spec=importlib.util.spec_from_file_location('suggest_target_type',EXEC/'suggest-links.py')
suggest=importlib.util.module_from_spec(spec);spec.loader.exec_module(suggest)


class SuggestTargetTypeTests(unittest.TestCase):
    def test_real_empty_missing_custom_and_explicit_target_types(self):
        for source_type in ('DecisionRecord','LessonRecord'):
            for field in ('type:', 'type: ""', '', 'type: Custom', 'type: DecisionRecord', 'type: Concept'):
                with self.subTest(source=source_type,target=field),tempfile.TemporaryDirectory() as tmp:
                    root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
                    source=d/'2026-02-02-source.md';source.write_text('---\ntitle: Quartz source\ntype: '+source_type+'\ntags: [migration]\n---\nEvidence')
                    (d/'2026-01-01-target.md').write_text('---\ntitle: Quartz target\n'+field+'\ntags: [migration]\n---\nEvidence')
                    subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
                    db=root/'.secondbrain/vault.fts5.db';before=db.read_bytes();conn=sqlite3.connect(db)
                    try:
                        recorded=conn.execute('SELECT type FROM nodes WHERE path=?',('brain/notes/2026-01-01-target.md',)).fetchone()[0]
                        rows=suggest.suggest_for_note(conn,str(source),tmp)
                        self.assertEqual(len(rows),1)
                        expected=suggest.infer_predicate(source_type,'brain/notes/2026-02-02-source.md',recorded,'brain/notes/2026-01-01-target.md',{'migration'})
                        self.assertEqual(rows[0]['predicate'],expected)
                        if not recorded:self.assertEqual(rows[0]['predicate'],'related_to')
                    finally:conn.close()
                    self.assertEqual(db.read_bytes(),before)


if __name__=='__main__':unittest.main()
