"""Pack traverses supported links-list wikilinks, not arbitrary list text."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'

class ContextPackWikilinkListTests(unittest.TestCase):
    def test_forms_scope_and_readonly(self):
        forms=['  - [[one]]','  - "[[one|Display]]"',"  - '[[one#Heading]]'",'  - [[one#^block|Display]] # comment','- [[brain/one.md]]']
        for form in forms:
            with self.subTest(form=form),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);d=root/'brain';d.mkdir()
                (d/'one.md').write_text('---\ntitle: One\n---\nNeighborMarker')
                (d/'wrong.md').write_text('---\ntitle: Wrong\n---\nWrongMarker')
                (d/'start.md').write_text('---\nlinks:\n'+form+'\nother:\n  - [[wrong]]\n---\nStartMarker\n[[wrong]]\n')
                before={p.name:p.read_bytes() for p in d.iterdir()};env=dict(os.environ,SECOND_BRAIN_DIR=tmp)
                r=subprocess.run(['bash',str(EXEC/'context-pack.sh'),'brain/start.md'],env=env,text=True,capture_output=True)
                self.assertEqual(r.returncode,0,r.stderr);self.assertIn('NeighborMarker',r.stdout);self.assertNotIn('WrongMarker',r.stdout)
                self.assertEqual({p.name:p.read_bytes() for p in d.iterdir()},before)

    def test_mixed_records_and_nested_examples(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain';d.mkdir()
            for name in ['one','two','three','wrong']:(d/(name+'.md')).write_text('---\ntitle: '+name+'\n---\n'+name+'Marker')
            (d/'start.md').write_text('---\nlinks:\n  - target: one\n    rel: references\n    examples:\n      - [[wrong]]\n  - "[[two|Display]]"\n  - rel: supersedes\n    target: three\n  # - [[wrong]]\n  - plain wrong\n---\nStart')
            r=subprocess.run(['bash',str(EXEC/'context-pack.sh'),'brain/start.md'],env=dict(os.environ,SECOND_BRAIN_DIR=tmp),text=True,capture_output=True)
            self.assertEqual(r.returncode,0,r.stderr)
            for name in ['one','two','three']:self.assertIn(name+'Marker',r.stdout)
            self.assertNotIn('wrongMarker',r.stdout)
            self.assertLess(r.stdout.index('threeMarker'),r.stdout.index('oneMarker'))

if __name__=='__main__':unittest.main()
