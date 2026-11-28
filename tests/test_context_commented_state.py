"""Commented known truth-state startup consistency, standalone and bounded."""
import importlib.util
import inspect
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

E = Path(__file__).resolve().parents[1] / 'execution'

def load(path, root):
 spec = importlib.util.spec_from_file_location('comment_context', path)
 mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
 mod.VAULT_DIR=root; mod.BRAIN_DIR=str(root/'brain'); mod.DB_PATH=str(root/'.secondbrain/vault.fts5.db')
 return mod

class ContextCommentedStateTests(unittest.TestCase):
 def test_standalone_three_paths_and_source_preservation(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp); (root/'brain/notes').mkdir(parents=True)
   isolated=root/'standalone';isolated.mkdir();shutil.copyfile(E/'context.py',isolated/'context.py')
   mod=load(isolated/'context.py',root);before={}
   for state in ('active','current','superseded','deprecated'):
    p=root/'brain/notes'/(state+'.md');p.write_text('---\nscope: quartz\ntitle: Quartz '+state+'\ntruth_state: "'+state+'" # checked\nstale_after: custom # untouched\n---\nQuartz marker')
    before[p]=p.read_bytes()
   def check():
    active,old=mod.get_scoped_knowledge('quartz',20)
    self.assertEqual(sorted(x['file'] for x in active),['brain/notes/active.md','brain/notes/current.md'])
    self.assertEqual([x['file'] for x in old],['brain/notes/superseded.md'])
    self.assertTrue(all(x['stale_after']=='custom # untouched' for x in active+old))
   check()
   subprocess.run([sys.executable,'-B',str(E/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
   check()
   self.assertEqual({p:p.read_bytes() for p in before},before)
   for p in before:p.write_text(p.read_text()+'\nBody-only change')
   check()
   for p in before:p.write_text(p.read_text().replace('# checked','# edited'))
   check()
 def test_legacy_unknown_malformed_and_last_field(self):
  with tempfile.TemporaryDirectory() as tmp:
   mod=load(E/'context.py',Path(tmp))
   for value in ('custom # comment','ſuperseded # long-s','actİve # unicode','"active\' # mismatch','active#inline','"active # inside"',' active trailing # comment','active\u2028# weird','', '  ACTIVE  '):
    self.assertEqual(mod._startup_last_truth_state('truth_state: '+value),value.strip().strip('"\'').lower(),value)
   self.assertEqual(mod._startup_last_truth_state('truth_state: deprecated # old\ntruth_state: active # new'),'active')
 def test_embedded_matcher_parity_without_import_dependency(self):
  spec=importlib.util.spec_from_file_location('comment_index',E/'indexer.py');idx=importlib.util.module_from_spec(spec);spec.loader.exec_module(idx)
  with tempfile.TemporaryDirectory() as tmp:
   mod=load(E/'context.py',Path(tmp))
   self.assertEqual(inspect.getsource(mod._startup_truth_state).replace('_startup_truth_state','_indexed_truth_state'),inspect.getsource(idx._indexed_truth_state))

if __name__=='__main__':unittest.main()
