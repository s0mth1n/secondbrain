"""Only an exact generated-style index wikilink registers a new slug."""
from pathlib import Path
import datetime
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT=Path(os.environ.get('NEW_NOTE_SCRIPT',str(Path(__file__).resolve().parents[1]/'execution/new-note.sh')))
INDEX='''# Index

| Note | Scope | Topic |
|---|---|---|

| Date | Decision | Scope | Context |
|---|---|---|---|

| Date | Lesson | Scope | Prevention |
|---|---|---|---|
'''
class NewNoteIndexMembershipTests(unittest.TestCase):
    def run_case(self,kind,collision,registered=False,recreate=False):
        with tempfile.TemporaryDirectory() as tmp:
            r=Path(tmp);(r/'brain/notes').mkdir(parents=True);(r/'execution').symlink_to(SCRIPT.parent);(r/'.gitignore').write_text('.secondbrain/\n');slug='ex';target=slug if kind=='note' else datetime.date.today().isoformat()+'-'+slug;extra=collision.replace('TARGET',target).replace('DIR',{'note':'notes','lesson':'lessons','decision':'decisions'}[kind]);before=INDEX+extra+'\n';(r/'INDEX.md').write_text(before);(r/'BOOT_INDEX.md').write_text('# Boot\n')
            env=dict(os.environ,SECOND_BRAIN_DIR=tmp,PATH=str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],GIT_CONFIG_PARAMETERS="'core.hooksPath'='/dev/null'")
            for args in (['init','-q'],['config','user.name','Synthetic'],['config','user.email','synthetic@example.invalid'],['add','.'],['commit','-qm','fixture']):subprocess.run(['git','-C',tmp,*args],env=env,check=True,capture_output=True)
            title='A [b] c' if recreate else 'Fresh Concept'
            x=subprocess.run(['bash',str(SCRIPT),kind,slug,'--title',title],env=env,capture_output=True,text=True,timeout=15)
            self.assertEqual(x.returncode,0,x.stdout+x.stderr);self.assertNotIn('Warning',x.stderr);self.assertNotIn('[WARN]',x.stderr);after=(r/'INDEX.md').read_text();self.assertIn(extra,after)
            if registered:self.assertEqual(after,before)
            else:self.assertEqual(after.count('[['+target+'|'+title+']]'),1);self.assertIn('[OK] Registered [['+target+']]',x.stdout)
            self.assertEqual(subprocess.check_output(['git','-C',tmp,'status','--porcelain']),b'');self.assertEqual(len(list((r/'brain').rglob('*.md'))),1)
            if recreate:
                note=next((r/'brain').rglob('*.md'));note.unlink()
                again=subprocess.run(['bash',str(SCRIPT),kind,slug,'--title','A [b] c'],env=env,capture_output=True,text=True,timeout=15)
                self.assertEqual(again.returncode,0,again.stdout+again.stderr);self.assertEqual((r/'INDEX.md').read_text(),after)


    def test_prose_alias_and_longer_targets_do_not_suppress_registration(self):
        for kind in ('note','lesson','decision'):
            for text in ('Prose TARGET Context', '[[TARGET-more|Other]]', '[[prefix-TARGET|Other]]', '[[other|TARGET]]', '[[TARGETmore]]','[[brain/../brain/ideas/TARGET]]','[[../TARGET]]','[[/TARGET]]'):
                with self.subTest(kind=kind,text=text):self.run_case(kind,text)

    def test_exact_generated_style_link_preserves_existing_registration(self):
        for kind in ('note','lesson','decision'):
            for text in ('[[TARGET|Existing label]]','[[TARGET]]','[[TARGET.md]]','[[brain/DIR/TARGET.md|Existing]]','[[ TARGET#Section | Existing ]]','[[TARGET|A [b] c]]','[[TARGET|A ] c]]',r'[[TARGET\|T]]','[[./TARGET]]','[[TARGET\n|T]]','[[brain/../brain/DIR/TARGET]]','[[brain/DIR/./TARGET.md|A]]','[[a/../TARGET]]'):
                with self.subTest(kind=kind,text=text):self.run_case(kind,text,True)

    def test_self_generated_bracket_label_after_delete_and_recreate(self):
        for kind in ('note','lesson','decision'):
            with self.subTest(kind=kind):self.run_case(kind,'No prior link',False,True)

if __name__=='__main__':unittest.main()
