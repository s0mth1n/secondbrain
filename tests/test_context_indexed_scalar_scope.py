"""Supported scalar scope selectors survive index creation and source changes."""
import importlib.util
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('indexed_scalar_scope',EXEC/'context.py')
ctx=importlib.util.module_from_spec(spec);spec.loader.exec_module(ctx)

class IndexedScalarScopeTests(unittest.TestCase):
    def test_sql_selector_parser_isolation_textnames_and_false_fields(self):
        cases=[('scope:\n  42','42',True),('scope:\n  yes','yes',True),('scope:\n  2001-13-45','2001-13-45',True),('scope:\n  '+'['*20000+']'*20000,'aster',False),('scope:\n  - aster','aster',False),('meta:\n  scope: aster','aster',False),('subscope: aster','aster',False),('SCOPE:\n  aster','aster',False)]
        with sqlite3.connect(':memory:') as conn:
            conn.create_function('startup_scope',1,ctx._indexed_startup_scope)
            for fm,project,expected in cases:
                with self.subTest(fm=fm[:25]):
                    raw='---\n'+fm+'\n---\nEvidence'
                    value=conn.execute('SELECT startup_scope(?)',(raw,)).fetchone()[0]
                    self.assertEqual(project in value,expected)

    def test_multiline_scope_survives_index_and_current_source_reparse(self):
        for scope in ['scope:\n  aster','scope: |\n  aster','scope: >-\n  aster\n  team']:
            with self.subTest(scope=scope),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True);p=d/'neutral.md'
                original='---\ntitle: Neutral\n'+scope+'\ntruth_state: active\n---\nEvidence'
                p.write_text(original)
                with mock.patch.multiple(ctx,VAULT_DIR=root,BRAIN_DIR=str(root/'brain'),DB_PATH=str(root/'.secondbrain/vault.fts5.db')):
                    self.assertEqual(len(ctx.get_scoped_knowledge('aster')[0]),1)
                    subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
                    self.assertEqual([n['file'] for n in ctx.get_scoped_knowledge('aster')[0]],['brain/notes/neutral.md'])
                    p.write_text(original.replace('Evidence','ChangedMarker'))
                    active,_=ctx.get_scoped_knowledge('aster');self.assertEqual(len(active),1);self.assertIn('ChangedMarker',active[0]['excerpt'])
                    p.write_text(original.replace('aster','other'))
                    self.assertEqual(ctx.get_scoped_knowledge('aster'),([],[]))

if __name__=='__main__':unittest.main()
