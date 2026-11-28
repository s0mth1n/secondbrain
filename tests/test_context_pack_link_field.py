"""Pack links come from links/target fields, not substring lookalikes."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

EXEC=Path(__file__).resolve().parents[1]/'execution'


class ContextPackLinkFieldTests(unittest.TestCase):
    def pack(self,root,fields):
        (root/'brain').mkdir(exist_ok=True)
        for name in ['one','two','wrong']:(root/('brain/'+name+'.md')).write_text('---\ntitle: '+name+'\n---\n'+name+'Marker')
        (root/'brain/start.md').write_text('---\n'+fields+'---\nStartMarker')
        return subprocess.run(['bash',str(EXEC/'context-pack.sh'),'brain/start.md'],env=dict(os.environ,SECOND_BRAIN_DIR=str(root)),capture_output=True,text=True,timeout=5)

    def test_missing_relation_does_not_lose_earlier_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            result=self.pack(Path(tmp),'links:\n  - target: brain/one.md\n  - target: brain/two.md\n')
            self.assertEqual(result.returncode,0,result.stderr);self.assertIn('oneMarker',result.stdout);self.assertIn('twoMarker',result.stdout)

    def test_lookalike_keys_comments_and_other_lists_do_not_become_targets(self):
        forms=['links:\n  - nottarget: brain/wrong.md\n    rel: related\n','links:\n  # target: brain/wrong.md\n  # rel: related\n','links:\n  - label: "target: brain/wrong.md"\n    rel: related\n','links:\n  - target: brain/one.md\nother:\n  - target: brain/wrong.md\n    rel: related\n']
        for fields in forms:
            with self.subTest(fields=fields),tempfile.TemporaryDirectory() as tmp:
                result=self.pack(Path(tmp),fields);self.assertEqual(result.returncode,0,result.stderr);self.assertNotIn('wrongMarker',result.stdout)

    def test_relation_before_target_and_supported_standard_record_both_traverse(self):
        with tempfile.TemporaryDirectory() as tmp:
            result=self.pack(Path(tmp),'links:\n  - rel: related_to\n    target: brain/one.md\n  - target: brain/two.md\n    rel: references\n')
            self.assertIn('oneMarker',result.stdout);self.assertIn('twoMarker',result.stdout)

    def test_simple_comments_quotes_indentless_and_nested_lookalikes(self):
        forms=['links:\n- target: "brain/one.md" # comment\n  rel: related\n- target: brain/two.md # comment\n',"links:\n  - rel: references\n    target: 'brain/one.md' # comment\n  - target: brain/two.md\n"]
        for fields in forms:
            with self.subTest(fields=fields),tempfile.TemporaryDirectory() as tmp:
                result=self.pack(Path(tmp),fields);self.assertIn('oneMarker',result.stdout);self.assertIn('twoMarker',result.stdout)
        with tempfile.TemporaryDirectory() as tmp:
            result=self.pack(Path(tmp),'links:\n  - target: brain/one.md\n    metadata:\n      target: brain/wrong.md\n    rel: references\n  - target: brain/two.md\n')
            self.assertIn('oneMarker',result.stdout);self.assertIn('twoMarker',result.stdout);self.assertNotIn('wrongMarker',result.stdout)


if __name__=='__main__':unittest.main()
