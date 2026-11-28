"""Explicit configured root aliases work; descendant symlinks stay refused."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('root_context',EXEC/'context.py')
ctx=importlib.util.module_from_spec(spec);spec.loader.exec_module(ctx)

class ContextConfiguredRootTests(unittest.TestCase):
    def test_configured_root_alias_preserves_indexed_and_fallback_sources(self):
        for indexed in [False,True]:
            with self.subTest(indexed=indexed),tempfile.TemporaryDirectory() as tmp:
                parent=Path(tmp);root=parent/'actual';d=root/'brain/notes';d.mkdir(parents=True);alias=parent/'alias';alias.symlink_to(root,target_is_directory=True)
                (d/'aster.md').write_text('---\ntitle: Aster\nscope: aster\ntruth_state: active\n---\nValidMarker')
                if indexed:subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',str(root)],check=True,capture_output=True)
                with mock.patch.multiple(ctx,VAULT_DIR=alias,BRAIN_DIR=str(alias/'brain'),DB_PATH=str(alias/'.secondbrain/vault.fts5.db')):
                    active,old=ctx.get_scoped_knowledge('aster');self.assertEqual([n['file'] for n in active],['brain/notes/aster.md']);self.assertEqual(old,[])
                    other=parent/'other.md';other.write_text('OutsideMarker');(d/'linked.md').symlink_to(other)
                    with self.assertRaises(OSError):ctx._read_startup_note('brain/notes/linked.md')

    def test_replaced_resolved_root_identity_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent=Path(tmp);root=parent/'actual';(root/'brain').mkdir(parents=True);(root/'brain/n.md').write_text('Original')
            alternate=parent/'replacement';(alternate/'brain').mkdir(parents=True);(alternate/'brain/n.md').write_text('Replacement')
            original=ctx.os.open;changed=False
            def swap(path,*args,**kwargs):
                nonlocal changed
                if str(path)==str(root) and not changed:
                    changed=True;root.rename(parent/'old');alternate.rename(root)
                return original(path,*args,**kwargs)
            with mock.patch.object(ctx,'VAULT_DIR',root),mock.patch.object(ctx.os,'open',swap):
                with self.assertRaisesRegex(OSError,'root changed'):ctx._read_startup_note('brain/n.md')

if __name__=='__main__':unittest.main()
