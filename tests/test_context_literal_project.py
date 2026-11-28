"""Project names are literal scoped selectors, not SQLite LIKE patterns."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

EXEC=Path(__file__).resolve().parents[1]/'execution'


class ContextLiteralProjectTests(unittest.TestCase):
    def test_literal_percent_backslash_and_version_base_with_index(self):
        for project in ['ops%name',r'ops\name','%','ops%name-v2']:
            with self.subTest(project=project),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);notes=root/'brain/notes';notes.mkdir(parents=True)
                base=project.removesuffix('-v2')
                for name,title in [('right',base),('wrong','opsOTHERname'),('wild','UnrelatedProject')]:
                    (notes/(name+'.md')).write_text('---\ntitle: '+title+'\ntruth_state: active\n---\n'+name+'Marker\n')
                result=subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',str(root)],capture_output=True,text=True);self.assertEqual(result.returncode,0,result.stderr)
                spec=importlib.util.spec_from_file_location('literal_context',EXEC/'context.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
                with mock.patch.multiple(module,VAULT_DIR=root,BRAIN_DIR=str(root/'brain'),DB_PATH=str(root/'.secondbrain/vault.fts5.db')):
                    active,old=module.get_scoped_knowledge(project,max_items=20)
                self.assertEqual([n['file'] for n in active],['brain/notes/right.md']);self.assertEqual(old,[])

    def test_normal_project_and_changed_source_still_use_literal_substring(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);notes=root/'brain/notes';notes.mkdir(parents=True)
            (notes/'right.md').write_text('---\ntitle: Aster Platform\ntruth_state: active\n---\nOriginalMarker\n')
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',str(root)],check=True,capture_output=True)
            spec=importlib.util.spec_from_file_location('literal_context_normal',EXEC/'context.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            with mock.patch.multiple(module,VAULT_DIR=root,BRAIN_DIR=str(root/'brain'),DB_PATH=str(root/'.secondbrain/vault.fts5.db')):
                self.assertEqual(len(module.get_scoped_knowledge('aster')[0]),1)
                path=notes/'right.md';path.write_text(path.read_text().replace('OriginalMarker','ChangedMarker'))
                self.assertIn('ChangedMarker',module.get_scoped_knowledge('aster')[0][0]['excerpt'])


if __name__=='__main__':unittest.main()
