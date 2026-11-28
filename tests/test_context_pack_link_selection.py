"""Context-pack shorthand links must not pick the first filename substring."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

EXEC=Path(__file__).resolve().parents[1]/'execution'


class ContextPackLinkSelectionTests(unittest.TestCase):
    def note(self,root,path,text,wiki=None):
        p=root/path;p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text('---\ntitle: Neutral\n'+('wiki_key: '+wiki+'\n' if wiki else '')+'---\n'+text)

    def pack(self,root,target):
        (root/'brain/start.md').write_text('---\nlinks:\n  - target: '+target+'\n    rel: references\n---\nStartMarker')
        return subprocess.run(['bash',str(EXEC/'context-pack.sh'),'brain/start.md'],env=dict(os.environ,SECOND_BRAIN_DIR=str(root)),capture_output=True,text=True,timeout=5)

    def test_substring_lookalike_is_not_a_link_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.note(root,'brain/notdatabase.md','WrongSubstringMarker')
            result=self.pack(root,'database');self.assertEqual(result.returncode,0,result.stderr)
            self.assertNotIn('WrongSubstringMarker',result.stdout)

    def test_ambiguous_shorthand_omitted_with_diagnostic_exact_path_still_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.note(root,'brain/notes/shared.md','FirstMarker');self.note(root,'brain/decisions/shared.md','SecondMarker')
            result=self.pack(root,'shared');self.assertEqual(result.returncode,0,result.stderr)
            self.assertNotIn('FirstMarker',result.stdout);self.assertNotIn('SecondMarker',result.stdout)
            self.assertIn('Ambiguous context-pack link',result.stderr)
            result=self.pack(root,'brain/decisions/shared.md');self.assertIn('SecondMarker',result.stdout);self.assertNotIn('FirstMarker',result.stdout)

    def test_unique_wiki_key_and_filename_alias_anchor_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.note(root,'brain/notes/target.md','SelectedMarker',wiki='unique-key')
            for target in ['unique-key','target','target.md','[[target#Heading|Display]]']:
                with self.subTest(target=target):
                    result=self.pack(root,target);self.assertEqual(result.returncode,0,result.stderr);self.assertIn('SelectedMarker',result.stdout)

    def test_alias_collisions_include_wiki_keys_and_case_variants(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.note(root,'brain/notes/first.md','FirstMarker',wiki='shared');self.note(root,'brain/notes/second.md','SecondMarker',wiki='SHARED')
            result=self.pack(root,'Shared');self.assertNotIn('FirstMarker',result.stdout);self.assertNotIn('SecondMarker',result.stdout);self.assertIn('Ambiguous',result.stderr)
            result=self.pack(root,'brain/notes/first');self.assertIn('FirstMarker',result.stdout);self.assertNotIn('SecondMarker',result.stdout)

    def test_body_wiki_examples_and_missing_qualified_paths_do_not_bind(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.note(root,'brain/notes/real.md','wiki_key: fake-key\nWrongMarker')
            for target in ['fake-key','missing/real.md']:
                with self.subTest(target=target):self.assertNotIn('WrongMarker',self.pack(root,target).stdout)


if __name__=='__main__':unittest.main()
