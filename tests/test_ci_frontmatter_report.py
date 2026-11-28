"""Worktree display consumes git status beyond its ten printed rows."""
from pathlib import Path
import os,shutil,sqlite3,subprocess,sys,tempfile,unittest
E=Path(__file__).resolve().parents[1]/'execution'
class CiFrontmatterReportTests(unittest.TestCase):
 def test_large_actual_frontmatter_report_continues(self):
  for conflict,want in [(0,2),(1,2),(2,2)]:
   with self.subTest(conflict=conflict),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);(root/'brain').mkdir();(root/'context').mkdir();scripts=root/'execution';scripts.mkdir();scratch=root/'tmp';scratch.mkdir();files=root/'files';files.mkdir()
    shutil.copyfile(E/'ci-validate.sh',scripts/'ci-validate.sh')
    for name,body in {'validate-wikilinks.sh':'#!/bin/bash\nexit 0\n','audit-edges.sh':'#!/bin/bash\nexit 0\n','graph-health.py':'raise SystemExit(0)\n','conflicts.py':'raise SystemExit('+str(conflict)+')\n'}.items():
     p=scripts/name;p.write_text(body);p.chmod(0o755)
    runtime=root/'python';runtime.write_text('#!/bin/bash\nif [[ "$1" == -c ]]; then exit 0; fi\nexec '+sys.executable+' "$@"\n');runtime.chmod(0o755)
    (root/'.secondbrain').mkdir()
    with sqlite3.connect(root/'.secondbrain/vault.fts5.db') as db:db.executescript('CREATE TABLE nodes(path TEXT); CREATE TABLE edges(source_path TEXT,target_path TEXT,rel TEXT);')
    subprocess.run(['git','init','-q',tmp],check=True,capture_output=True)
    for i in range(1200):(root/'brain'/('orphan-'+str(i).zfill(5)+'x'*80+'.md')).write_text('---\ntype: INVALID\nwiki_key: unique'+str(i)+'\ntruth_state: current\n---\nThis note contains sufficient meaningful prose to pass the content check. [[orphan-'+str((i+1)%1200).zfill(5)+'x'*80+']]')
    subprocess.run(['git','-C',tmp,'add','brain'],check=True,capture_output=True)
    index=subprocess.check_output(['git','-C',tmp,'ls-files','--stage','-z'])
    r=subprocess.run(['bash',str(scripts/'ci-validate.sh')],env=dict(os.environ,SECOND_BRAIN_DIR=tmp,SB_PYTHON=str(runtime),SB_GRAPH_HEALTH_PY=str(runtime),TMPDIR=str(scratch)),capture_output=True,text=True,timeout=15)
    self.assertEqual(r.returncode,want,r.stdout+r.stderr);self.assertIn('=== Summary ===',r.stdout);self.assertIn('1200 note(s) have invalid OKF',r.stdout);self.assertIn('3. Stale',r.stdout);self.assertIn('10. Indexed Graph Integrity',r.stdout);self.assertEqual(sum('Invalid/missing OKF type' in line for line in r.stdout.splitlines()),20);self.assertEqual(subprocess.check_output(['git','-C',tmp,'ls-files','--stage','-z']),index);self.assertEqual(list(scratch.iterdir()),[])
if __name__=='__main__':unittest.main()
