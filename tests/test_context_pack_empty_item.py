"""A bare list marker establishes indentation, not permission for a nested list."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'

class ContextPackEmptyItemTests(unittest.TestCase):
    def test_empty_marker_nested_items_and_valid_mapping(self):
        cases=[('links:\n  -\n    - [[wrong]]\n  - [[right]]\n',True),
               ('links:\n  -\n    - target: wrong\n  - target: right\n',True),
               ('links:\n-\n  - [[wrong]]\n- [[right]]\n',True),
               ('links:\n  -\n    target: right\n    rel: references\n',True),
               ('links:\n  -\n    - [[wrong]]\n',False),
               ('links:\n  - # comment\n    - [[wrong]]\n  - target: right\n',True)]
        for fields,want in cases:
            with self.subTest(fields=fields),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);d=root/'brain';d.mkdir()
                (d/'start.md').write_text('---\n'+fields+'---\nStart')
                (d/'right.md').write_text('RightMarker');(d/'wrong.md').write_text('WrongMarker')
                before={p.name:p.read_bytes() for p in d.iterdir()}
                r=subprocess.run(['bash',str(EXEC/'context-pack.sh'),'brain/start.md'],env=dict(os.environ,SECOND_BRAIN_DIR=tmp),text=True,capture_output=True)
                self.assertEqual(r.returncode,0,r.stderr);self.assertNotIn('WrongMarker',r.stdout);self.assertEqual('RightMarker' in r.stdout,want)
                self.assertEqual({p.name:p.read_bytes() for p in d.iterdir()},before)

if __name__=='__main__':unittest.main()
