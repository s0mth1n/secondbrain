"""Suggestion query tags share the indexer's bounded frontmatter grammar."""
import importlib.util
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import indexer
spec = importlib.util.spec_from_file_location('suggest_common_tags', EXEC / 'suggest-links.py')
suggest = importlib.util.module_from_spec(spec); spec.loader.exec_module(suggest)


class SuggestCommonTagsTests(unittest.TestCase):
    def test_real_query_uses_common_inline_scalar_block_and_comments(self):
        fields = ['tags: [quartz]', 'tags: quartz', 'tags:\n- quartz',
                  'tags:\n    - quartz', 'tags:\n  - quartz # trailing comment',
                  'tags: [quartz, {unsupported: nested}]', 'tags:\n  - quartz']
        for field in fields:
            with self.subTest(field=field), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp); d=root/'brain/notes'; d.mkdir(parents=True)
                source=d/'source.md'; source.write_text('---\ntitle: x\n'+field+'\n---\nSource')
                (d/'target.md').write_text('---\ntitle: y\ntags: [quartz]\n---\nEvidence')
                subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
                db=root/'.secondbrain/vault.fts5.db';before=db.read_bytes();original=source.read_bytes();conn=sqlite3.connect(db)
                try:
                    rows=suggest.suggest_for_note(conn,str(source),tmp)
                    self.assertEqual([r['path'] for r in rows],['brain/notes/target.md'])
                    self.assertEqual(rows[0]['shared_tags'],['quartz'])
                finally:conn.close()
                self.assertEqual((db.read_bytes(),source.read_bytes()),(before,original))

    def test_query_terms_follow_parser_and_existing_generic_filter_caps(self):
        class EmptyConnection:
            def create_function(self, *args): pass
            def execute(self, sql, params):
                self.query=params[0]
                return self
            def fetchall(self):return []
        fields=['tags: [alpha, "comma,tag", beta]', 'tags: [alpha, [nested], beta]',
                'tags: [alpha]]', 'tags:\n  - "alpha" # comment\n  - {key: value}',
                'tags: [decision, lesson, note, memory, alpha, beta, gamma, delta, epsilon]']
        for field in fields:
            with self.subTest(field=field),tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp)/'source.md';p.write_text('---\ntitle: x\n'+field+'\n---\nSource');c=EmptyConnection()
                self.assertEqual(suggest.suggest_for_note(c,str(p),tmp),[])
                tags=[t.lower() for t in indexer.parse_tags(field) if t.lower() not in {'decision','lesson','note','memory'}]
                expected=' OR '.join('"'+t.replace('"','""')+'"' for t in dict.fromkeys(tags[:4]))
                self.assertEqual(getattr(c,'query',''),expected)


if __name__=='__main__':unittest.main()
