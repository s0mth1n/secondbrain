"""Indexed startup selection retains no more than each nonnegative quota."""
import importlib.util
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('retained_context',EXEC/'context.py')
ctx=importlib.util.module_from_spec(spec);spec.loader.exec_module(ctx)

class StartupRetainedQuotaTests(unittest.TestCase):
    def test_retained_lists_bounded_with_same_results_and_exhaustion(self):
        for state in ['active','superseded']:
            for changed in [False,True]:
                with self.subTest(state=state,changed=changed),tempfile.TemporaryDirectory() as tmp:
                    root=Path(tmp);(root/'brain/decisions').mkdir(parents=True);side=root/'.secondbrain';side.mkdir();db=side/'db'
                    with sqlite3.connect(db) as c:
                        c.execute('CREATE TABLE vault(path,title,truth_state,stale_after,content,plane,tags)')
                        for i in range(80):
                            p=root/'brain/decisions'/f'aster-{i:02}.md';body='---\ntitle: Aster\ntruth_state: '+state+'\n---\nEvidence'
                            p.write_text(body+(' changed' if changed else ''));c.execute('INSERT INTO vault VALUES(?,?,?,?,?,?,?)',(p.relative_to(root).as_posix(),'Aster',state,'',body,'institutional','aster'))
                    def run(limit):
                        peaks=[0,0]
                        def trace(frame,event,arg):
                            if frame.f_code is ctx.get_scoped_knowledge.__code__:
                                for i,key in enumerate(['active_notes','superseded_notes']):peaks[i]=max(peaks[i],len(frame.f_locals.get(key,[])))
                            return trace
                        previous=sys.gettrace()
                        with mock.patch.multiple(ctx,VAULT_DIR=root,DB_PATH=str(db),BRAIN_DIR=str(root/'brain')),mock.patch.object(ctx,'_read_startup_note',wraps=ctx._read_startup_note) as read:
                            try:sys.settrace(trace);result=ctx.get_scoped_knowledge('aster',max_items=limit)
                            finally:sys.settrace(previous)
                        return result,peaks,read.call_count
                    result,peaks,reads=run(3)
                    self.assertEqual(reads,80);self.assertLessEqual(max(peaks),3)
                    target=0 if state=='active' else 1
                    self.assertEqual([r['file'] for r in result[target]],[f'brain/decisions/aster-{i:02}.md' for i in range(3)])
                    self.assertEqual(result[1-target],[])
                    result,peaks,reads=run(-1);self.assertEqual(len(result[target]),79);self.assertEqual(reads,80)

if __name__=='__main__':unittest.main()
