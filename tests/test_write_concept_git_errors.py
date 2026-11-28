"""Git inspection failures must never be reported as staged-work success."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
SCRIPT=Path(os.environ.get('WRITE_CONCEPT_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/write_concept.sh')))
class WriteConceptGitErrorTests(unittest.TestCase):
 def test_nonrepo_and_injected_diff_errors_keep_nonzero_after_saved_note(self):
  for mode in ('nonrepo','entry_error','postlock_error','entry_error_then_staged','invalid_nonrepo'):
   with self.subTest(mode=mode),tempfile.TemporaryDirectory() as tmp:
    r=Path(tmp);v=r/'secondbrain';(v/'brain/notes').mkdir(parents=True);(v/'execution').symlink_to(SCRIPT.parent);(v/'INDEX.md').write_text('# Index\n');(v/'BOOT_INDEX.md').write_text('# Boot\n');(v/'.gitignore').write_text('.secondbrain/\n');source=r/'input';source.write_text('invalid\n' if mode=='invalid_nonrepo' else '---\ntype: Concept\nwiki_key: fresh\ntruth_state: current\nlinks: []\n---\nBody\n');env=dict(os.environ,HOME=tmp,SECOND_BRAIN_DIR=str(v),PATH=str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
    def git(*a):return subprocess.check_output(['git','-C',str(v),*a],env=env)
    if 'nonrepo' not in mode:
     for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):git(*a)
     head=git('rev-parse','HEAD');stage=git('ls-files','--stage');b=r/'bin';b.mkdir();stub=b/'git';real=shutil.which('git');stub.write_text('#!/bin/bash\nif [[ " $* " == *" diff --cached --quiet "* ]]; then\n n=0; [[ ! -f "$GIT_COUNT" ]] || read -r n < "$GIT_COUNT"\n n=$((n+1)); printf "%s\\n" "$n" > "$GIT_COUNT"\n if [[ "$n" == "$ERROR_AT" ]]; then echo "Synthetic Git observation failed" >&2; exit 42; fi\n if [[ ${SECOND_STAGED:-0} == 1 && "$n" == 2 ]]; then exit 1; fi\nfi\nexec '+real+' "$@"\n');stub.chmod(0o755);env['PATH']=str(b)+os.pathsep+env['PATH'];env['GIT_COUNT']=str(r/'count');env['ERROR_AT']='2' if mode=='postlock_error' else '1';env['SECOND_STAGED']='1' if mode=='entry_error_then_staged' else '0'
    x=subprocess.run(['bash',str(SCRIPT),str(v/'brain/notes/fresh.md'),str(source)],env=env,capture_output=True,text=True,timeout=15);self.assertEqual(x.returncode,1 if mode=='invalid_nonrepo' else 128 if mode=='nonrepo' else 42,x.stdout+x.stderr);self.assertNotIn('auto-commit deferred',x.stderr);self.assertNotIn('Automatically committed',x.stdout)
    if mode=='invalid_nonrepo':self.assertFalse((v/'brain/notes/fresh.md').exists());self.assertIn('Missing YAML frontmatter',x.stderr)
    else:self.assertTrue((v/'brain/notes/fresh.md').is_file());self.assertIn('Git staged-state inspection failed',x.stderr)
    if 'nonrepo' not in mode:self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(git('ls-files','--stage'),stage)
 def test_home_vault_mismatch_commits_only_existing_generated_outputs(self):
  with tempfile.TemporaryDirectory() as tmp:
   r=Path(tmp);v=r/'vault';home=r/'home';home.mkdir();(v/'brain/notes').mkdir(parents=True);(v/'execution').symlink_to(SCRIPT.parent);(v/'INDEX.md').write_text('# Index\n');(v/'BOOT_INDEX.md').write_text('# Boot\n');(v/'.gitignore').write_text('.secondbrain/\n');source=r/'input';source.write_text('---\ntype: Concept\nwiki_key: fresh\ntruth_state: current\nlinks: []\n---\nBody\n');env=dict(os.environ,HOME=str(home),SECOND_BRAIN_DIR=str(v),PATH=str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
   def git(*a):return subprocess.check_output(['git','-C',str(v),*a],env=env)
   for a in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):git(*a)
   x=subprocess.run(['bash',str(SCRIPT),str(v/'brain/notes/fresh.md'),str(source)],env=env,capture_output=True,text=True,timeout=15);self.assertEqual(x.returncode,0,x.stdout+x.stderr);self.assertTrue((home/'secondbrain/.work/todo.jsonl').is_file());self.assertFalse((v/'.work/todo.jsonl').exists());self.assertEqual(set(git('show','--name-only','--format=','HEAD').decode().split()),{'brain/notes/fresh.md','BOOT_INDEX.md'});self.assertEqual(git('status','--porcelain'),b'')
if __name__=='__main__':unittest.main()
