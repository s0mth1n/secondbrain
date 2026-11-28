"""One scope parse per row and equivalent available YAML event backends."""
import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('cost_scope',EXEC/'context.py')
ctx=importlib.util.module_from_spec(spec);spec.loader.exec_module(ctx)

class ScopeCostTests(unittest.TestCase):
    def test_single_scope_parse_for_two_unmatched_project_selectors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);side=root/'.secondbrain';side.mkdir();db=side/'db'
            with sqlite3.connect(db) as c:
                c.execute('CREATE TABLE vault(path,title,truth_state,stale_after,content,plane,tags)')
                for i in range(10):c.execute('INSERT INTO vault VALUES(?,?,?,?,?,?,?)',(f'brain/notes/n{i}.md','Neutral','active','','---\nscope:\n  other\n---\nEvidence','institutional',''))
            with mock.patch.multiple(ctx,VAULT_DIR=root,BRAIN_DIR=str(root/'brain'),DB_PATH=str(db)),mock.patch.object(ctx,'_indexed_startup_scope',wraps=ctx._indexed_startup_scope) as parse:
                self.assertEqual(ctx.get_scoped_knowledge('aster-v2'),([],[]));self.assertEqual(parse.call_count,10)

    def test_event_backends_preserve_scalar_forms_and_refusals(self):
        import yaml
        variants=['scope:\n  aster','scope: |\n  aster','scope: >-\n  aster\n  team','scope:\n  42','scope:\n  yes','scope:\n  2001-13-45','scope:\n  "ast\\u0065r"','scope:\n  [aster]','scope:\n  *unknown','scope:\n  !!int 42','scope:\n  "aster','scope:\n  '+'['*20000+']'*20000]
        for fm in variants:
            with self.subTest(fm=fm[:30]):
                accelerated=ctx._fallback_startup_scope(fm)
                with mock.patch.object(yaml,'CSafeLoader',yaml.SafeLoader,create=True):pure=ctx._fallback_startup_scope(fm)
                self.assertEqual(accelerated,pure)

if __name__=='__main__':unittest.main()
