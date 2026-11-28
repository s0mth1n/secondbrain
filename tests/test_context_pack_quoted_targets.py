"""Quoted link targets retain escaped quotes rather than truncating scalars."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'

class ContextPackQuotedTargetTests(unittest.TestCase):
    def test_escaped_quotes_and_comments(self):
        cases=[('  - target: "brain/a\\\"b.md" # comment','a"b.md'),
               ("  - target: 'brain/it''s.md' # comment","it's.md"),
               ('  - "[[brain/a\\\"b.md|Display]]"','a"b.md'),
               ("  - '[[brain/it''s.md#Heading|Display]]'","it's.md")]
        for item,name in cases:
            with self.subTest(item=item),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);d=root/'brain';d.mkdir();(d/name).write_text('QuotedNeighborMarker')
                (d/'start.md').write_text('---\nlinks:\n'+item+'\n---\nStart')
                r=subprocess.run(['bash',str(EXEC/'context-pack.sh'),'brain/start.md'],env=dict(os.environ,SECOND_BRAIN_DIR=tmp),capture_output=True,text=True)
                self.assertEqual(r.returncode,0,r.stderr);self.assertIn('QuotedNeighborMarker',r.stdout)

    def test_bad_quotes_tail_and_nested_false_targets_stay_omitted(self):
        for item in ['  - target: "brain/wrong.md"suffix','  - target: "brain/wrong.md" extra','  - target: "brain/wrong.md','  - target: "brain/wrong.md\\q"',"  - target: 'brain/wrong.md'junk"]:
            with self.subTest(item=item),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);d=root/'brain';d.mkdir();(d/'wrong.md').write_text('WrongMarker');(d/'start.md').write_text('---\nlinks:\n'+item+'\n---\nStart')
                r=subprocess.run(['bash',str(EXEC/'context-pack.sh'),'brain/start.md'],env=dict(os.environ,SECOND_BRAIN_DIR=tmp),capture_output=True,text=True)
                self.assertEqual(r.returncode,0,r.stderr);self.assertNotIn('WrongMarker',r.stdout)

if __name__=='__main__':unittest.main()
