"""Immutable commit scope and fail-closed Git policy checks."""
import hashlib
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock
import test_refresh_project_markers as prior

EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('refresh_commit',EXEC/'refresh_commit.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class RefreshSnapshotCommitTests(unittest.TestCase):
    def fixture(self,base):
        vault,capsule,git=prior.RefreshProjectMarkerTests().fixture(base,'CuratedMarker\n')
        snapshot=base/'snapshot';snapshot.write_bytes(b'ImmutableGeneratedMarker\r\n')
        return vault,capsule,git,snapshot,hashlib.sha256(snapshot.read_bytes()).hexdigest()

    def test_immutable_blob_excludes_later_worktree_edits_and_preserves_unrelated_staged_blob(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);vault,capsule,git,snapshot,digest=self.fixture(base)
            (vault/'user.md').write_bytes(b'StagedUserMarker');git('add','user.md')
            real=module.git
            def boundary(repo,*args,**kwargs):
                if args[0]=='commit-tree':capsule.write_bytes(b'LaterEditorMarker')
                return real(repo,*args,**kwargs)
            with mock.patch.object(module,'git',side_effect=boundary):
                result=module.commit_snapshot(vault,capsule,snapshot,digest,'fixture immutable commit')
            self.assertTrue(result.startswith('committed '));self.assertEqual(capsule.read_bytes(),b'LaterEditorMarker')
            self.assertEqual(subprocess.check_output(['git','-C',str(vault),'show','HEAD:context/projects/demo.md']),snapshot.read_bytes())
            self.assertEqual(git('show','--pretty=','--name-only','HEAD').strip(),'context/projects/demo.md')
            self.assertEqual(git('show',':user.md'),'StagedUserMarker');self.assertEqual(git('diff','--cached','--name-only').strip(),'user.md')

    def test_policy_refusal_keeps_head_index_and_does_not_run_hook_or_filter(self):
        for kind in ['hook','hookspath-empty','signing','attributes','merge','detached','split','sparse','autocrlf','rebase','headlock']:
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp);vault,capsule,git,snapshot,digest=self.fixture(base)
                if kind=='hook':
                    hook=vault/'.git/hooks/pre-commit';hook.write_text('#!/bin/sh\ntouch HookShouldNotRun\n');hook.chmod(0o755)
                elif kind=='hookspath-empty':git('config','core.hooksPath','')
                elif kind=='signing':git('config','commit.gpgSign','true')
                elif kind=='attributes':(vault/'.gitattributes').write_text('*.md filter=fixture\n');git('config','filter.fixture.clean','touch FilterShouldNotRun; cat')
                elif kind=='merge':(vault/'.git/MERGE_HEAD').write_text(git('rev-parse','HEAD').strip())
                elif kind=='detached':git('checkout','--detach')
                elif kind=='split':git('update-index','--split-index')
                elif kind=='sparse':git('config','core.sparseCheckout','true')
                elif kind=='autocrlf':git('config','core.autocrlf','true')
                elif kind=='rebase':(vault/'.git/rebase-merge').mkdir()
                else:(vault/'.git/HEAD.lock').write_bytes(b'OtherLockMarker')
                head=git('rev-parse','HEAD');index=(vault/'.git/index').read_bytes()
                with self.assertRaises((module.SnapshotError,OSError)):module.commit_snapshot(vault,capsule,snapshot,digest,'fixture')
                self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual((vault/'.git/index').read_bytes(),index)
                self.assertFalse((vault/'HookShouldNotRun').exists());self.assertFalse((vault/'FilterShouldNotRun').exists())

    def test_cas_failure_preserves_real_index_and_concurrent_ref(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);vault,capsule,git,snapshot,digest=self.fixture(base);index=(vault/'.git/index').read_bytes();head=git('rev-parse','HEAD').strip();branch=git('symbolic-ref','HEAD').strip();real=module.git;other=None
            def boundary(repo,*args,**kwargs):
                nonlocal other
                if args[0]=='update-ref' and '-m' in args:
                    other=real(repo,'commit-tree',git('rev-parse','HEAD^{tree}').strip(),'-p',head,'-m','concurrent fixture').decode().strip();real(repo,'update-ref',branch,other,head)
                return real(repo,*args,**kwargs)
            with mock.patch.object(module,'git',side_effect=boundary):
                with self.assertRaises(module.SnapshotError):module.commit_snapshot(vault,capsule,snapshot,digest,'fixture')
            self.assertEqual(git('rev-parse','HEAD').strip(),other);self.assertEqual((vault/'.git/index').read_bytes(),index)
            self.assertFalse((vault/'.git/index.lock').exists());self.assertFalse((vault/'.git/HEAD.lock').exists())

    def test_post_ref_index_failure_reports_recovery_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);vault,capsule,git,snapshot,digest=self.fixture(base);head=git('rev-parse','HEAD');index=(vault/'.git/index').read_bytes()
            with mock.patch.object(module.os,'replace',side_effect=OSError('FixtureIndexPublicationFailure')):
                with self.assertRaisesRegex(module.SnapshotError,'RECOVERY REQUIRED'):module.commit_snapshot(vault,capsule,snapshot,digest,'fixture')
            self.assertNotEqual(git('rev-parse','HEAD'),head);self.assertEqual((vault/'.git/index').read_bytes(),index)
            self.assertEqual(subprocess.check_output(['git','-C',str(vault),'show','HEAD:context/projects/demo.md']),snapshot.read_bytes())

    def test_symbolic_head_switch_before_ref_update_refuses_without_switching_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);vault,capsule,git,snapshot,digest=self.fixture(base);head=git('rev-parse','HEAD').strip();index=(vault/'.git/index').read_bytes();git('branch','other');real=module.git
            def boundary(repo,*args,**kwargs):
                if args[0]=='commit-tree':real(repo,'symbolic-ref','HEAD','refs/heads/other')
                return real(repo,*args,**kwargs)
            with mock.patch.object(module,'git',side_effect=boundary):
                with self.assertRaisesRegex(module.SnapshotError,'Symbolic HEAD changed'):module.commit_snapshot(vault,capsule,snapshot,digest,'fixture')
            self.assertEqual(git('symbolic-ref','HEAD').strip(),'refs/heads/other');self.assertEqual(git('rev-parse','HEAD').strip(),head);self.assertEqual((vault/'.git/index').read_bytes(),index)

    def test_preexisting_index_lock_is_never_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);vault,capsule,git,snapshot,digest=self.fixture(base);lock=vault/'.git/index.lock';lock.write_bytes(b'OtherOwnerMarker')
            with self.assertRaises(module.SnapshotError):module.commit_snapshot(vault,capsule,snapshot,digest,'fixture')
            self.assertEqual(lock.read_bytes(),b'OtherOwnerMarker')

    def test_shell_shipped_merge_attributes_and_effective_sources_commit_without_driver(self):
        for source in ['shipped','global','info','nested','unset','set','union']:
            with self.subTest(source=source),tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp)
                with mock.patch.dict(os.environ,{'GIT_CONFIG_GLOBAL':str(base/'global-config'),'GIT_CONFIG_NOSYSTEM':'1'}):
                    vault,capsule,git,snapshot,digest=self.fixture(base)
                    attrs='*.md merge=frontmatter\n'
                    if source=='shipped':
                        (vault/'.gitattributes').write_bytes((EXEC.parent/'.gitattributes').read_bytes());git('add','.gitattributes');git('commit','-m','shipped attrs')
                    elif source=='global':
                        attrfile=base/'global-attributes';attrfile.write_text(attrs);git('config','--global','core.attributesFile',str(attrfile))
                    elif source=='nested':
                        (vault/'context/.gitattributes').write_text(attrs);git('add','context/.gitattributes');git('commit','-m','nested attrs')
                    else:
                        values={'unset':'*.md -merge\n','set':'*.md merge\n','union':'*.md merge=union\n'}
                        (vault/'.git/info/attributes').write_text(values.get(source,attrs))
                    git('config','merge.frontmatter.driver','touch MergeDriverShouldNotRun')
                    for key,value in [('core.autocrlf','false'),('commit.gpgSign','false'),('core.sparseCheckout','false'),('core.splitIndex','false'),('core.filemode','false'),('core.eol','crlf')]:git('config',key,value)
                    before=git('rev-parse','HEAD');result=prior.RefreshProjectMarkerTests().refresh(vault)
                    self.assertEqual(result.returncode,0,result.stderr);self.assertNotEqual(git('rev-parse','HEAD'),before)
                    self.assertEqual(subprocess.check_output(['git','-C',str(vault),'show','HEAD:context/projects/demo.md']),capsule.read_bytes())
                    self.assertFalse((vault/'MergeDriverShouldNotRun').exists());self.assertEqual(git('status','--porcelain'),'')

    def test_nonmerge_attributes_refuse_from_global_info_and_common_normalization_settings(self):
        for source in ['global','info','root']:
            for attribute in ['filter=fixture','text','-text','eol=lf','working-tree-encoding=UTF-8','ident','diff=fixture','custom=fixture','!filter']:
                with self.subTest(source=source,attribute=attribute),tempfile.TemporaryDirectory() as tmp:
                    base=Path(tmp)
                    with mock.patch.dict(os.environ,{'GIT_CONFIG_GLOBAL':str(base/'global-config'),'GIT_CONFIG_NOSYSTEM':'1'}):
                        vault,capsule,git,snapshot,digest=self.fixture(base)
                        target=base/'global-attributes' if source=='global' else vault/('.git/info/attributes' if source=='info' else '.gitattributes')
                        target.write_text('*.md merge=frontmatter '+attribute+'\n')
                        if source=='global':git('config','--global','core.attributesFile',str(target))
                        git('config','filter.fixture.clean','touch FilterShouldNotRun; cat')
                        head=git('rev-parse','HEAD');index=(vault/'.git/index').read_bytes()
                        # An explicitly unspecified attr is omitted by --all and has no policy.
                        if attribute=='!filter':
                            module.commit_snapshot(vault,capsule,snapshot,digest,'fixture');continue
                        with self.assertRaises(module.SnapshotError):module.commit_snapshot(vault,capsule,snapshot,digest,'fixture')
                        self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual((vault/'.git/index').read_bytes(),index)
                        self.assertFalse((vault/'FilterShouldNotRun').exists())


if __name__ == '__main__':unittest.main()
