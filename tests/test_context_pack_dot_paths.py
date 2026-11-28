"""Redundant /./ path spellings must not spend the bounded node window twice."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'

class ContextPackDotPathTests(unittest.TestCase):
    def test_same_note_dot_spelling_does_not_hide_distinct_neighbor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain';d.mkdir()
            (d/'start.md').write_text('---\nlinks:\n  - target: brain/one.md\n  - target: brain/./one.md\n  - target: brain/././one.md\n  - target: brain/two.md\n---\nStartMarker')
            (d/'one.md').write_text('OneMarker');(d/'two.md').write_text('TwoMarker')
            env=dict(os.environ,SECOND_BRAIN_DIR=tmp);before={p.name:p.read_bytes() for p in d.iterdir()}
            r=subprocess.run(['bash',str(EXEC/'context-pack.sh'),'brain/./start.md','--max-nodes','3'],env=env,text=True,capture_output=True)
            self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(r.stdout.count('OneMarker'),1);self.assertIn('TwoMarker',r.stdout)
            self.assertEqual(r.stdout.count('- brain/start.md -> brain/one.md'),1)
            self.assertEqual({p.name:p.read_bytes() for p in d.iterdir()},before)

    def test_symlink_and_parent_spelling_not_realpath_collapsed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain';d.mkdir();outside=root/'outside';outside.mkdir();(outside/'sub').mkdir()
            (d/'link').symlink_to(outside/'sub',target_is_directory=True)
            (outside/'one.md').write_text('OutsideMarker');(d/'one.md').write_text('InsideMarker')
            (d/'start.md').write_text('---\nlinks:\n  - target: brain/link/../one.md\n  - target: brain/one.md\n---\nStart')
            r=subprocess.run(['bash',str(EXEC/'context-pack.sh'),'brain/start.md'],env=dict(os.environ,SECOND_BRAIN_DIR=tmp),text=True,capture_output=True)
            self.assertEqual(r.returncode,0,r.stderr);self.assertIn('OutsideMarker',r.stdout);self.assertIn('InsideMarker',r.stdout)

if __name__=='__main__':unittest.main()
