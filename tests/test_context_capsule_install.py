"""Installed context code must use the caller's data-only vault."""
import importlib.util
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('context_capsule_install',EXEC/'context.py')
context=importlib.util.module_from_spec(spec);spec.loader.exec_module(context)

class ContextCapsuleInstallTests(unittest.TestCase):
    def test_json_yaml_markdown_data_only_vault_and_decoy_helper(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);projects=root/'context/projects';projects.mkdir(parents=True)
            (projects/'jsonproj.json').write_text(json.dumps({'project':'jsonproj','description':'SelectedJsonMarker'}))
            (projects/'yamlproj.yaml').write_text('project: yamlproj\ndescription: SelectedYamlMarker\n')
            (projects/'mdproj.md').write_text('# SelectedMarkdownMarker\n')
            with patch.object(context,'VAULT_DIR',root),patch.object(context,'PROJECTS_DIR',str(projects)):
                for project,marker in [('jsonproj','SelectedJsonMarker'),('yamlproj','SelectedYamlMarker'),('mdproj','SelectedMarkdownMarker')]:
                    with self.subTest(project=project):self.assertIn(marker,context.get_project_capsule(project))
                self.assertEqual(context.get_project_capsule('missing'),'')
                exe=root/'execution';exe.mkdir();decoy=exe/'context-capsule.sh';decoy.write_text('#!/bin/sh\necho WrongExecutableMarker\n');decoy.chmod(0o755)
                self.assertNotIn('WrongExecutableMarker',context.get_project_capsule('jsonproj'))

    def test_actual_context_cli_selected_json_capsule(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'context/projects';p.mkdir(parents=True)
            (p/'quartz.json').write_text(json.dumps({'project':'quartz','description':'SelectedCliCapsuleMarker'}))
            r=subprocess.run([sys.executable,str(EXEC/'context.py'),'quartz'],env=dict(os.environ,SECOND_BRAIN_DIR=tmp),capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr);self.assertIn('SelectedCliCapsuleMarker',r.stdout)

if __name__=='__main__':unittest.main()
