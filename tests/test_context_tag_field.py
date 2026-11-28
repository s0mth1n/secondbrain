"""Startup tag matching is confined to the actual top-level tags field."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest import mock

EXEC=Path(__file__).resolve().parents[1]/'execution'


class ContextTagFieldTests(unittest.TestCase):
    def load(self,root):
        spec=importlib.util.spec_from_file_location('tag_field_context',EXEC/'context.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        mod.VAULT_DIR=root;mod.BRAIN_DIR=str(root/'brain');mod.DB_PATH=str(root/'absent.db');return mod

    def test_fallback_inline_block_and_quoted_tags_match_but_other_lists_do_not(self):
        forms={'inline':'tags: [aster, other]\n','quoted':'tags: ["aster", \'other\']\n','block':'tags:\n  - aster\n  - other\n','blockquoted':'tags:\n  - "aster"\n','otherlist':'tags: [other]\nrelated:\n  - aster\n','unrelated':'related:\n  - aster\n','body':'tags: [other]\n','nested':'metadata:\n  tags: [aster]\n','comment':'tags:\n  # aster\n  - other\n'}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);notes=root/'brain/notes';notes.mkdir(parents=True)
            for name,field in forms.items():
                (notes/(name+'.md')).write_text('---\ntitle: Neutral\n'+field+'truth_state: active\n---\nBody asterMarker\n')
            mod=self.load(root);active,old=mod.get_scoped_knowledge('aster',max_items=30)
            self.assertEqual({Path(n['file']).stem for n in active},{'inline','quoted','block','blockquoted'});self.assertEqual(old,[])

    def test_changed_source_uses_same_tag_field_without_other_list_leak(self):
        with tempfile.TemporaryDirectory() as tmp:
            mod=self.load(Path(tmp))
            good='---\ntitle: Neutral\ntags: [aster]\n---\nGoodBody\n'
            bad='---\ntitle: Neutral\ntags:\n  - other\nrelated:\n  - aster\n---\nWrongBody\n'
            self.assertIsNotNone(mod._changed_startup_note(good,'brain/notes/neutral.md',('aster','aster')))
            self.assertIsNone(mod._changed_startup_note(bad,'brain/notes/neutral.md',('aster','aster')))

    def test_common_scalar_comment_and_quoted_comma_forms(self):
        with tempfile.TemporaryDirectory() as tmp:
            mod=self.load(Path(tmp))
            cases={
                'tags: aster':['aster'],
                'tags: aster, other':['aster, other'],
                'tags: "aster" # comment':['aster'],
                "tags: 'aster' # comment":['aster'],
                'tags: [aster, other] # comment':['aster','other'],
                'tags: ["aster, other", "hash # retained"] # comment':['aster, other','hash # retained'],
                "tags: ['it''s aster', 'other']": ["it's aster",'other'],
                'tags:\n  - aster # comment\n  - "other, thing"':['aster','other, thing'],
                'tags: ["a]b", "comma,quote"]':['a]b','comma,quote'],
            }
            for text,expected in cases.items():
                with self.subTest(text=text):self.assertEqual(mod._startup_tags(text),expected)
            for text in ['tags: ["aster"','tags: ["aster, other]','tags: {nested: aster}','tags: &alias','tags: *alias','tags: |']:
                with self.subTest(refusal=text):self.assertEqual(mod._startup_tags(text),[])
            self.assertEqual(mod._startup_tags('tags: [aster, [nested]]'), ['aster'])
            body='---\ntitle: Neutral\ntags: "two, words" # aster\n---\nNeutralBody'
            self.assertIsNone(mod._changed_startup_note(body,'brain/notes/neutral.md',('aster','aster')))
            self.assertIsNotNone(mod._changed_startup_note(body,'brain/notes/neutral.md',('two, words','two, words')))


if __name__=='__main__':unittest.main()
