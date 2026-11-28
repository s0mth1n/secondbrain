"""Refused concept writes must remove only their own staging tempfile."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
SCRIPT=Path(os.environ.get('WRITE_CONCEPT_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/write_concept.sh')))
VALID='---\ntype: Concept\nwiki_key: fresh\ntruth_state: current\nlinks: []\n---\nPrivate exact body\n'
class WriteConceptTempCleanupTests(unittest.TestCase):
 def test_temp_cleanup_on_validation_source_failure_and_success(self):
  for mode in ('bad_frontmatter','missing_field','superseded','missing_source','directory_source','success'):
   for stdin in (False,True):
    if stdin and mode in ('missing_source','directory_source'):continue
    with self.subTest(mode=mode,stdin=stdin),tempfile.TemporaryDirectory() as tmp:
     r=Path(tmp);v=r/'secondbrain';(v/'brain/notes').mkdir(parents=True);(v/'execution').symlink_to(SCRIPT.parent);(v/'INDEX.md').write_text('# Index\n');(v/'BOOT_INDEX.md').write_text('# Boot\n');(v/'.gitignore').write_text('.secondbrain/\n');scratch=r/'private temp';scratch.mkdir();foreign=scratch/'tmp.foreign';foreign.write_bytes(b'KEEP OTHER');foreign_ino=foreign.stat().st_ino;source=r/'input';content='Private invalid body\n' if mode=='bad_frontmatter' else '---\ntype: Concept\n---\nPrivate body\n' if mode=='missing_field' else VALID;source.write_text(content)
     if mode=='missing_source':source.unlink()
     if mode=='directory_source':source.unlink();source.mkdir()
     dest=v/'brain/notes/fresh.md'
     if mode=='superseded':dest.write_text('---\ntruth_state: superseded\n---\nOld note\n')
     before=dest.read_bytes() if dest.exists() else None;env=dict(os.environ,HOME=tmp,SECOND_BRAIN_DIR=str(v),TMPDIR=str(scratch),PATH=str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
     def git(*a):return subprocess.check_output(['git','-C',str(v),*a],env=env)
     for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):git(*a)
     head=git('rev-parse','HEAD');stage=git('ls-files','--stage');x=subprocess.run(['bash',str(SCRIPT),str(dest),'-' if stdin else str(source)],input=content if stdin else None,env=env,capture_output=True,text=True,timeout=10);self.assertEqual(x.returncode,0 if mode=='success' else 1,x.stdout+x.stderr);self.assertEqual(list(scratch.iterdir()),[foreign]);self.assertEqual(foreign.read_bytes(),b'KEEP OTHER');self.assertEqual(foreign.stat().st_ino,foreign_ino)
     if mode=='success':self.assertIn('Private exact body',dest.read_text());self.assertNotEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('status','--porcelain'),b'');self.assertTrue((v/'.secondbrain/vault.fts5.db').exists())
     else:
      self.assertEqual(dest.read_bytes() if dest.exists() else None,before);self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),stage);self.assertFalse((v/'.secondbrain/vault.fts5.db').exists());self.assertFalse((v/'.work').exists())
      if mode=='bad_frontmatter':self.assertIn('Missing YAML frontmatter',x.stderr)
      elif mode=='missing_field':self.assertIn('Missing required OKF field',x.stderr)
      elif mode=='superseded':self.assertIn('Refusing to overwrite',x.stderr)
if __name__=='__main__':unittest.main()
