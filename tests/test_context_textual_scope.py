"""Project names are text even when YAML would implicitly type the scalar."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest import mock
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('textual_scope',EXEC/'context.py')
ctx=importlib.util.module_from_spec(spec);spec.loader.exec_module(ctx)

class TextualScopeTests(unittest.TestCase):
    def test_unquoted_multiline_names_keep_text_identity(self):
        for project in ['42','yes','false','null','2024-01-01','2001-13-45','9'*5000]:
            with self.subTest(project=project[:20]),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
                (d/'neutral.md').write_text('---\ntitle: Neutral\nscope:\n  '+project+'\n---\nEvidence')
                with mock.patch.multiple(ctx,VAULT_DIR=root,BRAIN_DIR=str(root/'brain'),DB_PATH=str(root/'absent')):
                    active,old=ctx.get_scoped_knowledge(project)
                self.assertEqual([r['file'] for r in active],['brain/notes/neutral.md']);self.assertEqual(old,[])

    def test_collections_aliases_and_explicit_nonstring_tags_not_names(self):
        for raw in ['[42]','{name: yes}','*missing','!!int 42']:
            self.assertEqual(ctx._fallback_startup_scope('scope:\n  '+raw),'')

if __name__=='__main__':unittest.main()
