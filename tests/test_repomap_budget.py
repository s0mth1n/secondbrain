"""Zero token budget must not silently disable the repository-map cap."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('repomap_budget',EXEC/'repomap.py')
repomap=importlib.util.module_from_spec(spec);spec.loader.exec_module(repomap)

class RepomapBudgetTests(unittest.TestCase):
    def test_zero_budgets_emit_no_entries_and_do_not_walk(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'example.py').write_text('def revealed():\n    pass\n')
            for kwargs in [{'max_tokens':0},{'max_lines':0},{'max_lines':0,'max_tokens':0}]:
                with self.subTest(kwargs=kwargs),mock.patch.object(repomap.os,'walk',side_effect=AssertionError('zero budget must not traverse')),mock.patch.object(repomap,'load_gitignore_patterns',side_effect=AssertionError('zero budget must not read ignore file')):
                    text=repomap.generate_repomap(tmp,**kwargs)
                    self.assertIn('# Repomap for:',text);self.assertNotIn('example.py',text);self.assertNotIn('revealed',text)

    def test_negative_budgets_refused_before_walk(self):
        for kwargs in [{'max_tokens':-1},{'max_lines':-1},{'max_depth':-1}]:
            with self.subTest(kwargs=kwargs),mock.patch.object(repomap.os,'walk',side_effect=AssertionError('invalid budget must not traverse')):
                with self.assertRaisesRegex(ValueError,'nonnegative'):repomap.generate_repomap('.',**kwargs)

    def test_positive_and_unbounded_controls_and_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'example.py';p.write_text('def visible():\n    pass\n')
            text=repomap.generate_repomap(tmp,max_tokens=None);self.assertIn('example.py',text);self.assertIn('- function: visible',text)
            bounded=repomap.generate_repomap(tmp,max_lines=1);self.assertIn('example.py',bounded);self.assertNotIn('- function:',bounded)
            r=subprocess.run([sys.executable,str(EXEC/'repomap.py'),tmp,'--max-tokens','0'],capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr);self.assertNotIn('example.py',r.stdout)
            for flag in ['--max-tokens','--max-lines','--max-depth']:
                r=subprocess.run([sys.executable,str(EXEC/'repomap.py'),tmp,flag,'-1'],capture_output=True,text=True)
                self.assertEqual(r.returncode,2);self.assertIn('nonnegative',r.stderr);self.assertNotIn('Traceback',r.stderr)
            self.assertEqual(p.read_text(),'def visible():\n    pass\n')

if __name__=='__main__':unittest.main()
