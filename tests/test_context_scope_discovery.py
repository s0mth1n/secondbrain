"""A recorded top-level project scope is discoverable with or without index."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

EXEC=Path(__file__).resolve().parents[1]/'execution'


class ContextScopeDiscoveryTests(unittest.TestCase):
    def load(self,root):
        spec=importlib.util.spec_from_file_location('scope_discovery',EXEC/'context.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
        m.VAULT_DIR=root;m.BRAIN_DIR=str(root/'brain');m.DB_PATH=str(root/'.secondbrain/vault.fts5.db');return m

    def test_scope_only_note_survives_index_creation_and_current_source_scope_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'brain/notes/neutral.md';p.parent.mkdir(parents=True)
            p.write_text('---\ntitle: Neutral\nscope: aster\ntruth_state: active\n---\nUsefulScopeMarker')
            m=self.load(root);self.assertEqual(len(m.get_scoped_knowledge('aster')[0]),1)
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',str(root)],check=True,capture_output=True)
            self.assertEqual([n['file'] for n in m.get_scoped_knowledge('aster')[0]],['brain/notes/neutral.md'])
            p.write_text(p.read_text().replace('scope: aster','scope: other'))
            self.assertEqual(m.get_scoped_knowledge('aster'),([],[]))

    def test_scope_candidate_does_not_match_body_nested_or_unclosed_frontmatter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);notes=root/'brain/notes';notes.mkdir(parents=True)
            for name,content in {'body':'---\ntitle: Neutral\n---\nscope: aster\nWrongBodyMarker','nested':'---\ntitle: Neutral\nmetadata:\n  scope: aster\n---\nWrongNestedMarker','unclosed':'---\ntitle: Neutral\nscope: aster\nWrongUnclosedMarker','valid':'---\ntitle: Neutral\nscope: "aster"\n---\nUsefulMarker'}.items():(notes/(name+'.md')).write_text(content)
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',str(root)],check=True,capture_output=True)
            m=self.load(root);self.assertEqual([n['file'] for n in m.get_scoped_knowledge('aster',max_items=30)[0]],['brain/notes/valid.md'])


if __name__=='__main__':unittest.main()
