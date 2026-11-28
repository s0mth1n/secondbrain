"""Known states with outside comments remain eligible for exact status filters."""
from pathlib import Path
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(E))
import indexer

class CommentedStateTests(unittest.TestCase):
 def test_known_plain_and_quoted_comment_forms(self):
  for state in ('active','current','superseded','deprecated'):
   for scalar in (state,state.upper(),'"'+state+'"',"'"+state+"'"):
    for comment in (' # reason','\t# reason',' #',' # "quoted" reason'):
     raw='---\ntruth_state: '+scalar+comment+'\n---\nBody'
     self.assertEqual(indexer.parse_note_metadata(raw,'brain/n.md')[2],'active' if state in ('active','current') else state)
 def test_all_other_scalar_results_stay_legacy(self):
  for value in ('active','current','deprecated','custom # comment','ſuperseded # long-s','"ſuperseded" # long-s','actİve # dotted-i','active#custom','"active # custom"',"'deprecated # custom'",'"active\' # bad',"'active\" # bad",'active # comment\u2028deprecated','active\u2028# reason','active # reason\rnext','"active"#nospace','active trailing # comment','[active] # comment','', '  ACTIVE  '):
   raw='---\ntruth_state: '+value+'\n---\nBody'
   expected=value.strip().strip('"\'').lower()
   if expected in ('active','current'):expected='active'
   # Inside a comment scalar separators are comment data, as physical LF is the boundary.
   if value in ('active # comment\u2028deprecated','active # reason\rnext'):expected='active'
   self.assertEqual(indexer.parse_note_metadata(raw,'brain/n.md')[2],expected,value)
 def test_actual_rebuild_filter_and_source_preservation(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'brain').mkdir();before={}
   for state in ('active','current','superseded','deprecated'):
    p=root/'brain'/(state+'.md');p.write_text('---\ntitle: Quartz '+state+'\ntruth_state: "'+state+'" # explicit status\n---\nQuartz marker')
    before[p.name]=p.read_bytes()
   result=subprocess.run([sys.executable,'-B',str(E/'indexer.py'),'--rebuild',tmp],capture_output=True,text=True)
   self.assertEqual(result.returncode,0,result.stderr)
   with sqlite3.connect(root/'.secondbrain/vault.fts5.db') as db:
    self.assertEqual(db.execute('SELECT path,truth_state FROM nodes ORDER BY path').fetchall(),[('brain/active.md','active'),('brain/current.md','active'),('brain/deprecated.md','deprecated'),('brain/superseded.md','superseded')])
   for state in ('active','deprecated','superseded'):
    result=subprocess.run(['bash',str(E/'search-fts.sh'),'Quartz','--status',state,'--format','json'],env=dict(os.environ,SECOND_BRAIN_DIR=tmp),capture_output=True,text=True)
    self.assertEqual(result.returncode,0,result.stderr)
    self.assertEqual(sorted(r['path'] for r in json.loads(result.stdout)),['brain/active.md','brain/current.md'] if state=='active' else ['brain/'+state+'.md'])
   self.assertEqual({p.name:p.read_bytes() for p in root.glob('brain/*.md')},before)

if __name__=='__main__':unittest.main()
