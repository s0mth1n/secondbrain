"""Historical graph traversal preserves content with exact state warnings."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

EXEC=Path(__file__).resolve().parents[1]/'execution'


class ContextPackStateWarningTests(unittest.TestCase):
    def pack(self,root):
        return subprocess.run(['bash',str(EXEC/'context-pack.sh'),'brain/start.md'],env=dict(os.environ,SECOND_BRAIN_DIR=str(root)),capture_output=True,text=True,timeout=5)

    def test_deprecated_and_superseded_warn_while_content_and_replacement_remain(self):
        for state in ['deprecated','superseded','"Deprecated"',"'SUPERSEDED'",'superseded # reason','deprecated # reason','"superseded" # reason',"'deprecated' # reason"]:
            with self.subTest(state=state),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);(root/'brain').mkdir()
                (root/'brain/start.md').write_text('---\ntruth_state: '+state+'\nlinks:\n  - target: brain/replacement.md\n    rel: replaced_by\n---\nHistoricalMarker')
                (root/'brain/replacement.md').write_text('---\ntruth_state: active\n---\nReplacementMarker')
                result=self.pack(root);self.assertEqual(result.returncode,0,result.stderr)
                expected='DEPRECATED' if 'deprecated' in state.lower() else 'SUPERSEDED'
                self.assertIn('THIS CONCEPT IS '+expected,result.stdout);self.assertIn('HistoricalMarker',result.stdout);self.assertIn('ReplacementMarker',result.stdout)

    def test_custom_active_and_body_lookalikes_do_not_get_retired_warning(self):
        for metadata in ['truth_state: active','truth_state: current','truth_state: not-superseded','truth_state: formerly-deprecated','title: superseded','',"truth_state: \"superseded'","truth_state: 'deprecated\"",'truth_state: superseded#custom','truth_state: "superseded # custom"','metadata:\n  truth_state: superseded']:
            with self.subTest(metadata=metadata),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);(root/'brain').mkdir()
                (root/'brain/start.md').write_text('---\n'+metadata+'\n---\ntruth_state: superseded\nBodyMarker')
                result=self.pack(root);self.assertEqual(result.returncode,0,result.stderr)
                self.assertNotIn('CRITICAL WARNING',result.stdout);self.assertIn('BodyMarker',result.stdout)


if __name__=='__main__':unittest.main()
