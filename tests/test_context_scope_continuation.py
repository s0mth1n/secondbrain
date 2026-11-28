"""Retain legitimate indented scalar scope without matching nested fields."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest import mock
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('continued_scope',EXEC/'context.py')
ctx=importlib.util.module_from_spec(spec);spec.loader.exec_module(ctx)

class ScopeContinuationTests(unittest.TestCase):
    def test_scalar_continuations_and_non_scalar_boundaries(self):
        cases={'literal':('scope: |\n  aster\n',True),'folded':('scope: >-\n  aster\n  team\n',True),'plain':('scope:\n  aster\n',True),'foldedplain':('scope:\n  aster\n  team\n',True),'quoted':('scope:\n  "aster"\n',True),'upper':('SCOPE:\n  aster\n',True),'map':('scope:\n  project: aster\n',False),'list':('scope:\n  - aster\n',False),'nextfield':('scope:\nowner: aster\n',False),'nested':('meta:\n  scope:\n    aster\n',False),'suffix':('subscope:\n  aster\n',False),'null':('scope:\n  null\n',False),'number':('scope:\n  123\n',False),'other':('scope:\n  other\nsummary: aster\n',False)}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
            for name,(metadata,_) in cases.items():(d/(name+'.md')).write_text('---\ntitle: Neutral\n'+metadata+'---\nEvidence')
            with mock.patch.multiple(ctx,VAULT_DIR=root,BRAIN_DIR=str(root/'brain'),DB_PATH=str(root/'absent')):
                active,old=ctx.get_scoped_knowledge('aster',max_items=100)
            self.assertEqual([Path(n['file']).stem for n in active],sorted(k for k,(_,ok) in cases.items() if ok));self.assertEqual(old,[])

if __name__=='__main__':unittest.main()
