"""Parent components after symlinks must survive source labels unchanged."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'

class ContextPackParentLabelTests(unittest.TestCase):
    def test_external_parent_target_not_mislabeled_as_internal(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);root=base/'vault';d=root/'brain';d.mkdir(parents=True);outside=base/'outside';(outside/'sub').mkdir(parents=True)
            (d/'sl').symlink_to(outside/'sub',target_is_directory=True)
            source=d/'start.md';source.write_text('---\nlinks:\n  - target: brain/sl/../one.md\n  - target: brain/one.md\n---\nStart')
            (outside/'one.md').write_text('ExternalMarker');(d/'one.md').write_text('InternalMarker')
            raw=str(root)+'/brain/sl/../one.md';env=dict(os.environ,SECOND_BRAIN_DIR=str(root))
            r=subprocess.run(['bash',str(EXEC/'context-pack.sh'),'brain/start.md'],env=env,text=True,capture_output=True)
            self.assertEqual(r.returncode,0,r.stderr);self.assertIn('### Node: '+raw+'\nExternalMarker',r.stdout)
            self.assertIn('### Node: brain/one.md\nInternalMarker',r.stdout)
            self.assertIn('- brain/start.md -> '+raw,r.stdout)
            self.assertEqual(r.stdout.count('### Node: brain/one.md'),1)
            r=subprocess.run(['bash',str(EXEC/'context-pack.sh'),raw],env=env,text=True,capture_output=True)
            self.assertEqual(r.returncode,0,r.stderr);self.assertIn('# ContextPack (Generated from '+raw+')',r.stdout)
            self.assertIn('### Node: '+raw+'\nExternalMarker',r.stdout)

if __name__=='__main__':unittest.main()
