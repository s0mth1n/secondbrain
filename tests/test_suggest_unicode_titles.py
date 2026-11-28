"""Lexical Unicode title recall, not translation or semantic similarity."""
import importlib.util
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(EXEC))
spec=importlib.util.spec_from_file_location('suggest_unicode',EXEC/'suggest-links.py')
suggest=importlib.util.module_from_spec(spec);spec.loader.exec_module(suggest)

class SuggestUnicodeTitleTests(unittest.TestCase):
    def test_real_untagged_unicode_title_recall(self):
        for title in ['Кварцевый проект','Ελληνική μνήμη','知识管理系统','नमस्ते परियोजना','Café mémoire','Cafe\u0301 me\u0301moire']:
            with self.subTest(title=title),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
                source=d/'source.md';source.write_text('---\ntitle: '+title+'\n---\nEvidence')
                (d/'target.md').write_text('---\ntitle: '+title+'\n---\nEvidence')
                (d/'other.md').write_text('---\ntitle: Unrelated material\n---\nEvidence')
                subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
                db=root/'.secondbrain/vault.fts5.db';before=db.read_bytes();conn=sqlite3.connect(db)
                try:
                    rows=suggest.suggest_for_note(conn,str(source),tmp)
                    self.assertEqual([r['slug'] for r in rows],['target'])
                    self.assertEqual(rows[0]['shared_tags'],[]);self.assertEqual(rows[0]['predicate'],'related_to')
                finally:conn.close()
                self.assertEqual(db.read_bytes(),before)

    def test_lexical_shapes_and_ascii_policy(self):
        self.assertEqual(suggest.title_query_words('The Alpha42Beta under_score foo-bar X ab'),['the','foo','bar'])
        self.assertEqual(suggest.title_query_words('КВАРЦ Café Cafe\u0301 नमस्ते'),['кварц','café','café','नमस्ते'])
        self.assertEqual(suggest.title_query_words('12 \u0301 x ab 你好'),[])

if __name__=='__main__':unittest.main()
