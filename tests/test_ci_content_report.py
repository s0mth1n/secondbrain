"""Worktree display consumes git status beyond its ten printed rows."""
from pathlib import Path
import os,shutil,sqlite3,subprocess,sys,tempfile,unittest
E=Path(__file__).resolve().parents[1]/'execution'
class CiContentReportTests(unittest.TestCase):
 def test_large_actual_content_report_classes_continue(self):
  for shape,want in [('island',1),('stub',1),('placeholder',2)]:
   conflict=0
   with self.subTest(shape=shape),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);(root/'brain').mkdir();(root/'context').mkdir();scripts=root/'execution';scripts.mkdir();scratch=root/'tmp';scratch.mkdir();files=root/'files';files.mkdir()
    shutil.copyfile(E/'ci-validate.sh',scripts/'ci-validate.sh')
    for name,body in {'validate-wikilinks.sh':'#!/bin/bash\nexit 0\n','audit-edges.sh':'#!/bin/bash\nexit 0\n','graph-health.py':'raise SystemExit(0)\n','conflicts.py':'raise SystemExit('+str(conflict)+')\n'}.items():
     p=scripts/name;p.write_text(body);p.chmod(0o755)
    runtime=root/'python';runtime.write_text('#!/bin/bash\nif [[ "$1" == -c ]]; then exit 0; fi\nexec '+sys.executable+' "$@"\n');runtime.chmod(0o755)
    (root/'.secondbrain').mkdir()
    with sqlite3.connect(root/'.secondbrain/vault.fts5.db') as db:db.executescript('CREATE TABLE nodes(path TEXT); CREATE TABLE edges(source_path TEXT,target_path TEXT,rel TEXT);')
    subprocess.run(['git','init','-q',tmp],check=True,capture_output=True)
    for i in range(1200):
     nxt='note-'+str((i+1)%1200).zfill(5)+'x'*80
     prose='This note contains sufficient meaningful prose to pass the content check.'
     body=prose if shape=='island' else ('[['+nxt+']]' if shape=='stub' else prose+' [[slug]]')
     (root/'brain'/('note-'+str(i).zfill(5)+'x'*80+'.md')).write_text('---\ntype: Concept\nwiki_key: unique'+str(i)+'\ntruth_state: current\n# [['+nxt+']]\n---\n'+body)

    subprocess.run(['git','-C',tmp,'add','brain'],check=True,capture_output=True)
    index=subprocess.check_output(['git','-C',tmp,'ls-files','--stage','-z'])
    r=subprocess.run(['bash',str(scripts/'ci-validate.sh')],env=dict(os.environ,SECOND_BRAIN_DIR=tmp,SB_PYTHON=str(runtime),SB_GRAPH_HEALTH_PY=str(runtime),TMPDIR=str(scratch)),capture_output=True,text=True,timeout=15)
    self.assertEqual(r.returncode,want,r.stdout+r.stderr);self.assertIn('=== Summary ===',r.stdout);self.assertIn('10. Indexed Graph Integrity',r.stdout);self.assertEqual(subprocess.check_output(['git','-C',tmp,'ls-files','--stage','-z']),index);self.assertEqual(list(scratch.iterdir()),[])
    if shape=='island':self.assertIn('1200 note(s) currently have 0 body',r.stdout);self.assertEqual(r.stdout.count('[ISLAND]'),5)
    if shape=='stub':self.assertIn('1200 note(s) contain almost no content',r.stdout);self.assertEqual(r.stdout.count('[STUB]'),10)
    if shape=='placeholder':self.assertIn('forbidden placeholder wikilinks',r.stdout);self.assertEqual(r.stdout.count('[PLACEHOLDER]'),1200)
if __name__=='__main__':unittest.main()
