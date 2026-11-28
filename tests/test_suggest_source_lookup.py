"""A source-note shorthand cannot silently choose among multiple matches."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
spec = importlib.util.spec_from_file_location('suggest_lookup', EXEC/'suggest-links.py')
suggest = importlib.util.module_from_spec(spec); spec.loader.exec_module(suggest)


class SuggestSourceLookupTests(unittest.TestCase):
    def test_unique_legacy_suffix_and_explicit_path_controls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'brain/notes/2026-01-01-topic.md';p.parent.mkdir(parents=True);p.write_text('note')
            for query in ('topic','topic.md','2026-01-01-topic','brain/notes/2026-01-01-topic.md',str(p)):
                self.assertEqual(suggest.find_note_path(tmp,query),str(p))
            self.assertIsNone(suggest.find_note_path(tmp,'absent'))

    def test_all_fallback_matches_refuse_regardless_walk_order(self):
        for names in (('a/topic.md','b/topic.md'), ('a/2026-topic.md','b/2025-topic.md'),
                      ('a/topic.md','b/2026-topic.md')):
            with self.subTest(names=names),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);paths=[]
                for rel in names:
                    p=root/'brain'/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('note');paths.append(p)
                original=list(os.walk(root/'brain'))
                for walk in (original,list(reversed(original))):
                    with mock.patch.object(suggest.os,'walk',return_value=iter(walk)):
                        with self.assertRaisesRegex(ValueError,'Ambiguous') as exc:suggest.find_note_path(tmp,'topic')
                    for p in paths:self.assertIn(str(p.relative_to(root)),str(exc.exception))
                self.assertEqual(suggest.find_note_path(tmp,str(paths[0].relative_to(root))),str(paths[0]))

    def test_real_cli_refuses_ambiguous_before_suggestion_and_does_not_mutate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for rel in ('brain/notes/a/topic.md','brain/notes/b/topic.md'):
                p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('---\ntitle: Quartz source\n---\nEvidence')
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            before={str(p):p.read_bytes() for p in root.rglob('*') if p.is_file() and not p.name.endswith(('-wal','-shm'))}
            env={**os.environ,'SECOND_BRAIN_DIR':tmp}
            result=subprocess.run([sys.executable,str(EXEC/'suggest-links.py'),'topic'],env=env,capture_output=True,text=True)
            self.assertEqual(result.returncode,1);self.assertIn('Ambiguous',result.stderr);self.assertEqual(result.stdout,'')
            for p,data in before.items():self.assertEqual(Path(p).read_bytes(),data)
            exact=subprocess.run([sys.executable,str(EXEC/'suggest-links.py'),'brain/notes/a/topic.md'],env=env,capture_output=True,text=True)
            self.assertEqual(exact.returncode,0,exact.stderr)


    def test_unmatched_explicit_directory_never_borrows_basename(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'brain/actual/topic.md';p.parent.mkdir(parents=True);p.write_text('---\ntitle: Quartz source\n---\nEvidence')
            for query in ['brain/missing/topic.md','missing/topic','missing/topic.md',str(root/'missing/topic.md')]:
                with self.subTest(query=query):self.assertIsNone(suggest.find_note_path(tmp,query))
            for query in ['topic','topic.md','brain/actual/topic','brain/actual/topic.md',str(p)]:
                self.assertEqual(suggest.find_note_path(tmp,query),str(p))
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            before=p.read_bytes()
            result=subprocess.run([sys.executable,str(EXEC/'suggest-links.py'),'brain/missing/topic.md'],env=dict(os.environ,SECOND_BRAIN_DIR=tmp),capture_output=True,text=True)
            self.assertEqual(result.returncode,1,result.stdout+result.stderr)
            self.assertIn('not found',result.stderr);self.assertNotIn('Suggested Graph',result.stdout)
            self.assertEqual(p.read_bytes(),before)

if __name__=='__main__':unittest.main()
