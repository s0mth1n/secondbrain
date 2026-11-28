"""Opt-in, data-only ambiguity records preserve the legacy parse contract."""
from pathlib import Path
import contextlib
import importlib.util
import io
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

E = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(E))
import indexer

RAW = '---\ntitle: Quartz source\nlinks:\n  - target: brain/one.md\n    meta:\n    - target: brain/two.md\n      rel: references\n---\nBody'
PATH = 'brain/source.md'

class AmbiguityCollectionTests(unittest.TestCase):
 def test_opt_in_records_keep_return_and_existing_contents(self):
  before = indexer.parse_note_metadata(RAW, PATH)
  records = [{'existing': True}]
  self.assertEqual(indexer.parse_note_metadata(RAW, PATH, ambiguities=records), before)
  self.assertEqual(len(before), 7)
  self.assertEqual(before[-1], [{'target':'brain/one.md'}, {'target':'brain/two.md','rel':'references'}])
  self.assertEqual(records, [{'existing':True}, {'code':'ambiguous-link-boundary','path':PATH,'line':6}])
 def test_boundaries_and_physical_lines(self):
  for header in ('meta:', 'my key:', 'note: |', '"meta":'):
   raw = RAW.replace('meta:',header).replace('title: Quartz source','title: Quartz\u2028source')
   records=[]; indexer.parse_note_metadata(raw,PATH, ambiguities=records)
   self.assertEqual(records,[{'code':'ambiguous-link-boundary','path':PATH,'line':6}])
  for body in ('    meta:\n      - target: false\n  - target: two\n', '  - target: two\n'):
   records=[]
   indexer.parse_note_metadata('---\nlinks:\n  - target: one\n'+body+'---\nBody',PATH,ambiguities=records)
   self.assertEqual(records,[])
 def test_invalid_collectors_never_invoke_callbacks(self):
  class Bad(list):
   def append(self,value): raise RuntimeError('callback invoked')
  for sink in (None,{},object(),Bad()):
   self.assertEqual(indexer.parse_note_metadata(RAW,PATH,ambiguities=sink),indexer.parse_note_metadata(RAW,PATH))
 def test_no_stream_access_or_output(self):
  class Bad:
   def fileno(self):raise RuntimeError('unexpected fileno')
   def write(self,value):raise RuntimeError('unexpected write')
  for stream in (None,Bad(),io.StringIO()):
   records=[]
   with contextlib.redirect_stderr(stream),contextlib.redirect_stdout(io.StringIO()) as out:
    result=indexer.parse_note_metadata(RAW,PATH,ambiguities=records)
   self.assertEqual(out.getvalue(),'');self.assertEqual(len(records),1);self.assertEqual(len(result),7)
 def test_import_no_descriptor_cost(self):
  code="""import sys,os,importlib.util
sys.path.insert(0,sys.argv[1]);import indexer
before=len(os.listdir('/proc/self/fd'));instances=[]
for i in range(50):
 spec=importlib.util.spec_from_file_location('probe'+str(i),sys.argv[1]+'/indexer.py')
 module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);instances.append(module)
assert len(os.listdir('/proc/self/fd'))==before
print('ok')
"""
  result=subprocess.run([sys.executable,'-B','-c',code,str(E)],capture_output=True,text=True,check=True)
  self.assertEqual(result.stdout,'ok\n');self.assertEqual(result.stderr,'')
 def test_real_rebuild_and_consumers_stay_silent_with_full_closed_sinks(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);d=root/'brain';d.mkdir();(d/'source.md').write_text(RAW)
   for name in ('one','two'):(d/(name+'.md')).write_text('---\ntitle: Quartz '+name+'\n---\nBody')
   env=dict(os.environ,SECOND_BRAIN_DIR=tmp,PYTHONWARNINGS='error')
   for args in ([sys.executable,'-B',str(E/'indexer.py'),'--rebuild',tmp],[sys.executable,'-B',str(E/'suggest-links.py'),'source'],[sys.executable,'-B',str(E/'suggest-links.py'),'--all'],['bash',str(E/'clean-vault.sh'),'--dry-run']):
    normal=subprocess.run(args,capture_output=True,text=True,env=env,timeout=20)
    self.assertEqual(normal.returncode,0,normal.stderr);self.assertNotIn('AMBIGUOUS',normal.stderr)
    for sink in ('full','closed'):
     with open('/dev/full','w') as full:
      options=dict(stdout=subprocess.PIPE,text=True,env=env,timeout=20)
      if sink=='full':options['stderr']=full
      else:options['preexec_fn']=lambda:os.close(2)
      result=subprocess.run(args,**options)
     self.assertEqual(result.returncode,0);self.assertEqual(result.stdout,normal.stdout)
   with sqlite3.connect(root/'.secondbrain/vault.fts5.db') as db:
    self.assertEqual(db.execute('SELECT target_path FROM edges WHERE source_path=? ORDER BY target_path',(PATH,)).fetchall(),[('brain/one.md',),('brain/two.md',)])
   self.assertEqual((d/'source.md').read_text(),RAW)

if __name__ == '__main__':unittest.main()
