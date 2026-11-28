"""Nonstring or malformed scope cannot take down unrelated startup notes."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest import mock
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('isolated_scope',EXEC/'context.py')
ctx=importlib.util.module_from_spec(spec);spec.loader.exec_module(ctx)

class ScopeParserIsolationTests(unittest.TestCase):
    def test_typed_and_deep_values_do_not_break_assembly(self):
        for value in ['2001-13-45','['*20000+']'*20000,'9'*20000,'!!python/object:os.system x','*unknown','"aster']:
            with self.subTest(prefix=value[:20]),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
                (d/'good.md').write_text('---\ntitle: Good\nscope: aster\n---\nGoodMarker')
                (d/'bad.md').write_text('---\ntitle: Bad\nscope:\n  '+value+'\n---\nBadMarker')
                with mock.patch.multiple(ctx,VAULT_DIR=root,BRAIN_DIR=str(root/'brain'),DB_PATH=str(root/'absent')),mock.patch.object(ctx,'get_project_capsule',return_value=''),mock.patch.object(ctx,'get_agent_baton',return_value=''):
                    text=ctx.assemble_context('aster','generic')
                self.assertIn('GoodMarker',text);self.assertNotIn('BadMarker',text)

if __name__=='__main__':unittest.main()
