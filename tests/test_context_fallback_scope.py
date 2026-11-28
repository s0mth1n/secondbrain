"""Fallback scope discovery reads a complete top-level field, not substrings."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest import mock
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('fallback_scope_context',EXEC/'context.py')
ctx=importlib.util.module_from_spec(spec);spec.loader.exec_module(ctx)

class ContextFallbackScopeTests(unittest.TestCase):
    def test_nested_suffixed_and_empty_fields_not_project_scope(self):
        cases={'nested':'metadata:\n  scope: aster\n','suffix':'subscope: aster\n','empty':'scope:\nsummary: aster\n','valid':'scope: "aster"\n','upper':'SCOPE: aster\n'}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
            for name,metadata in cases.items():(d/(name+'.md')).write_text('---\ntitle: Neutral\n'+metadata+'---\nEvidence')
            with mock.patch.multiple(ctx,VAULT_DIR=root,BRAIN_DIR=str(root/'brain'),DB_PATH=str(root/'missing')):
                active,old=ctx.get_scoped_knowledge('aster',max_items=100)
            self.assertEqual([n['file'] for n in active],['brain/notes/upper.md','brain/notes/valid.md']);self.assertEqual(old,[])

if __name__=='__main__':unittest.main()
