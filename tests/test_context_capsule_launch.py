"""Launch-only helper failures use existing Markdown fallback."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('context_launch',EXEC/'context.py')
context=importlib.util.module_from_spec(spec);spec.loader.exec_module(context)

class ContextCapsuleLaunchTests(unittest.TestCase):
    def test_real_nonexecutable_and_bad_interpreter(self):
        for executable,body in [(False,'#!/bin/sh\necho Wrong\n'),(True,'#!/nonexistent/context/interpreter\n')]:
            with self.subTest(executable=executable),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);exe=root/'execution';exe.mkdir();helper=exe/'context-capsule.sh';helper.write_text(body);helper.chmod(0o755 if executable else 0o644)
                projects=root/'context/projects';projects.mkdir(parents=True);(projects/'quartz.md').write_text('# RetainedMarkdown\n')
                with patch.object(context,'_script_dir',exe),patch.object(context,'VAULT_DIR',root),patch.object(context,'PROJECTS_DIR',str(projects)):
                    self.assertEqual(context.get_project_capsule('quartz'),'# RetainedMarkdown')
                    self.assertEqual(context.get_project_capsule('missing'),'')

    def test_launch_oserror_does_not_swallow_unrelated_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);projects=root/'context/projects';projects.mkdir(parents=True);(projects/'quartz.md').write_bytes(b'\xff')
            with patch.object(context,'PROJECTS_DIR',str(projects)),patch.object(context.subprocess,'run',side_effect=PermissionError('launch')):
                with self.assertRaises(UnicodeDecodeError):context.get_project_capsule('quartz')
            with patch.object(context.subprocess,'run',side_effect=RuntimeError('programming error')):
                with self.assertRaises(RuntimeError):context.get_project_capsule('quartz')

if __name__=='__main__':unittest.main()
