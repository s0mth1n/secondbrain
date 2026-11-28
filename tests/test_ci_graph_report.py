"""Indexed graph operational failure preserves CI error class and summary."""
from pathlib import Path
import os,shutil,sqlite3,subprocess,sys,tempfile,unittest
E=Path(__file__).resolve().parents[1]/'execution'
class CiGraphReportTests(unittest.TestCase):
 def test_actual_database_shapes_and_prior_error(self):
  for shape,want in [('unresolved-large',2),('islands-large',2),('both-large',2)]:
   with self.subTest(shape=shape),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);(root/'brain').mkdir();(root/'context').mkdir();scripts=root/'execution';scripts.mkdir();scratch=root/'tmp';scratch.mkdir()
    shutil.copyfile(E/'ci-validate.sh',scripts/'ci-validate.sh')
    for name,body in {'validate-wikilinks.sh':'#!/bin/bash\nexit 0\n','audit-edges.sh':'#!/bin/bash\nexit 0\n','graph-health.py':'raise SystemExit(0)\n','conflicts.py':'raise SystemExit('+('2' if shape=='prior-error' else '0')+')\n'}.items():
     p=scripts/name;p.write_text(body);p.chmod(0o755)
    runtime=root/'python';runtime.write_text('#!/bin/bash\nif [[ "$1" == -c ]]; then exit 0; fi\nexec '+sys.executable+' "$@"\n');runtime.chmod(0o755)
    (root/'.secondbrain').mkdir();db=root/'.secondbrain/vault.fts5.db'
    if shape in ('corrupt','prior-error'):db.write_bytes(b'not sqlite')
    elif shape!='missing':
     with sqlite3.connect(db) as c:
      if shape=='schema':c.execute('CREATE TABLE unrelated(value TEXT)')
      else:
       c.executescript('CREATE TABLE nodes(path TEXT);CREATE TABLE edges(source_path TEXT,target_path TEXT,rel TEXT);')
       if shape in ('unresolved-large','both-large'):c.executemany('INSERT INTO edges VALUES(?,?,?)',[('absentA','absentB'+'x'*100+str(i),'references') for i in range(2500)])
       if shape in ('islands-large','both-large'):c.executemany('INSERT INTO nodes VALUES(?)',[('brain/island'+'x'*100+str(i)+'.md',) for i in range(2500)])
    subprocess.run(['git','init','-q',tmp],check=True,capture_output=True)
    before={str(p.relative_to(root)):p.read_bytes() for p in root.rglob('*') if p.is_file() and '.git' not in p.parts}
    r=subprocess.run(['bash',str(scripts/'ci-validate.sh')],env=dict(os.environ,SECOND_BRAIN_DIR=tmp,SB_PYTHON=str(runtime),SB_GRAPH_HEALTH_PY=str(runtime),TMPDIR=str(scratch)),capture_output=True,text=True,timeout=15)
    self.assertEqual(r.returncode,want,r.stdout+r.stderr);self.assertIn('=== Summary ===',r.stdout);self.assertEqual(list(scratch.iterdir()),[])
    self.assertEqual({str(p.relative_to(root)):p.read_bytes() for p in root.rglob('*') if p.is_file() and '.git' not in p.parts},before)
    if shape in ('corrupt','schema','prior-error'):self.assertIn('Indexed graph integrity incomplete (exit 1)',r.stdout);self.assertIn('Traceback',r.stderr);self.assertNotIn('Traceback',r.stdout);self.assertIn('[FAIL] Errors detected',r.stdout)
    else:self.assertNotIn('integrity incomplete',r.stdout)
    if shape in ('unresolved-large','both-large'):self.assertIn('2500 unresolved graph edge(s)',r.stdout)
    if shape in ('islands-large','both-large'):self.assertIn('2500 institutional island(s)',r.stdout)
if __name__=='__main__':unittest.main()
