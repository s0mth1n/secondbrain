"""Predicate inference must use the source type actually recorded in metadata."""
import importlib.util
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(EXEC))
spec=importlib.util.spec_from_file_location('suggest_type',EXEC/'suggest-links.py')
suggest=importlib.util.module_from_spec(spec);spec.loader.exec_module(suggest)
import indexer


class SuggestSourceTypeTests(unittest.TestCase):
    def test_real_untyped_source_not_promoted_to_decision(self):
        fields=['', 'type:', 'type: DecisionRecord\ntype: note',
                'type: note\ntype: DecisionRecord', 'type: LessonRecord', 'type: DecisionRecord']
        for field in fields:
            with self.subTest(field=field),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
                source=d/'source.md';raw='---\ntitle: Quartz source\n'+field+'\n---\nEvidence';source.write_text(raw)
                (d/'concept.md').write_text('---\ntitle: Quartz concept\ntype: Concept\n---\nEvidence')
                subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
                db=root/'.secondbrain/vault.fts5.db';before=db.read_bytes();conn=sqlite3.connect(db)
                try:
                    rows=suggest.suggest_for_note(conn,str(source),tmp)
                    self.assertEqual(len(rows),1)
                    recorded=conn.execute('SELECT type FROM nodes WHERE path=?',('brain/notes/source.md',)).fetchone()[0]
                    self.assertEqual(recorded,indexer.parse_note_metadata(raw,'brain/notes/source.md')[1])
                    self.assertEqual(rows[0]['predicate'],'implements' if recorded=='DecisionRecord' else 'related_to')
                finally:conn.close()
                self.assertEqual(db.read_bytes(),before)

    def test_plain_no_frontmatter_uses_note_not_decision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
            source=d/'quartz-source.md';source.write_text('Plain source')
            (d/'concept.md').write_text('---\ntitle: Quartz concept\ntype: Concept\n---\nEvidence')
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            conn=sqlite3.connect(root/'.secondbrain/vault.fts5.db')
            try:self.assertEqual(suggest.suggest_for_note(conn,str(source),tmp)[0]['predicate'],'related_to')
            finally:conn.close()


if __name__=='__main__':unittest.main()
