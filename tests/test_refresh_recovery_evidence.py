"""Recovery packets are evidence only; no automated repair or replay."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest
from unittest import mock
import test_refresh_snapshot_commit as prior

module = prior.module
recovery = module.refresh_recovery


class RefreshRecoveryEvidenceTests(unittest.TestCase):
    def fixture(self, base):
        return prior.RefreshSnapshotCommitTests().fixture(base)

    def test_partial_publication_retains_private_evidence_and_repeated_shell_refuses_before_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault,capsule,git,snapshot,digest=self.fixture(Path(tmp));index=(vault/'.git/index').read_bytes()
            with mock.patch.object(module.os,'replace',side_effect=OSError('InjectedPublicationFailure')):
                with self.assertRaisesRegex(module.SnapshotError,'RECOVERY REQUIRED'):
                    module.commit_snapshot(vault,capsule,snapshot,digest,'fixture')
            packets=list((vault/'.git').glob(recovery.PREFIX+'*'));self.assertEqual(len(packets),1);packet=packets[0]
            self.assertEqual(stat.S_IMODE(packet.stat().st_mode),0o700)
            for path in packet.iterdir():
                self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600);self.assertEqual(path.stat().st_uid,os.geteuid())
            record=json.loads((packet/'manifest.json').read_text());self.assertIn('unconfirmed',record['state'])
            self.assertEqual(record['prepared_index_sha256'],hashlib.sha256((packet/'prepared-index').read_bytes()).hexdigest())
            self.assertEqual(record['original_index_sha256'],hashlib.sha256(index).hexdigest())
            self.assertEqual((vault/'.git/index').read_bytes(),index)
            before=capsule.read_bytes();head=git('rev-parse','HEAD')
            result=prior.prior.RefreshProjectMarkerTests().refresh(vault)
            self.assertNotEqual(result.returncode,0);self.assertIn('UNRESOLVED REFRESH EVIDENCE',result.stderr)
            self.assertEqual(capsule.read_bytes(),before);self.assertEqual(git('rev-parse','HEAD'),head)
            self.assertEqual((vault/'.git/index').read_bytes(),index)

    def test_packet_write_failures_never_attempt_ref_and_incomplete_packets_remain(self):
        for failure in ['index','manifest','crash']:
            with self.subTest(failure=failure),tempfile.TemporaryDirectory() as tmp:
                vault,capsule,git,snapshot,digest=self.fixture(Path(tmp));head=git('rev-parse','HEAD');index=(vault/'.git/index').read_bytes();write=recovery.write_private
                def injected(path,payload):
                    if (failure=='index' and path.name=='prepared-index') or (failure in ['manifest','crash'] and path.name=='manifest.json'):
                        if failure=='crash':raise KeyboardInterrupt('InjectedCrash')
                        raise OSError('InjectedPacketWriteFailure')
                    return write(path,payload)
                with mock.patch.object(recovery,'write_private',side_effect=injected):
                    with self.assertRaisesRegex(OSError,'before ref attempt'):
                        module.commit_snapshot(vault,capsule,snapshot,digest,'fixture')
                self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual((vault/'.git/index').read_bytes(),index)
                self.assertEqual(len(recovery.unresolved(vault/'.git')),1)
                self.assertFalse((vault/'.git/index.lock').exists())

    def test_stale_tampered_symlink_or_unrelated_matching_entry_is_never_read_or_deleted(self):
        for kind in ['file','symlink','directory']:
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp);vault,capsule,git,snapshot,digest=self.fixture(base)
                sentinel=base/'sentinel';sentinel.write_text('PrivateSentinel');entry=vault/'.git'/(recovery.PREFIX+'unrelated')
                if kind=='file':entry.write_text('NotJSON')
                elif kind=='symlink':entry.symlink_to(sentinel)
                else:entry.mkdir();(entry/'unrelated').write_text('DoNotRemove')
                before=capsule.read_bytes();head=git('rev-parse','HEAD')
                result=prior.prior.RefreshProjectMarkerTests().refresh(vault)
                self.assertNotEqual(result.returncode,0);self.assertIn('UNRESOLVED',result.stderr)
                self.assertEqual(capsule.read_bytes(),before);self.assertEqual(git('rev-parse','HEAD'),head)
                self.assertTrue(entry.is_symlink() or entry.exists());self.assertEqual(sentinel.read_text(),'PrivateSentinel')

    def test_cleanup_refuses_extra_replaced_tampered_or_permissive_owned_files(self):
        for kind in ['extra','replacement','tamper','mode','owner']:
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
                packet,inode,owned=recovery.prepare(Path(tmp),b'PreparedIndex',{'branch':'refs/heads/demo'})
                path=packet/'prepared-index'
                if kind=='extra':(packet/'unrelated').write_text('DoNotRemove')
                elif kind=='replacement':path.unlink();path.write_bytes(b'Replacement')
                elif kind=='tamper':path.write_bytes(b'TamperedIndex')
                elif kind=='mode':path.chmod(0o644)
                if kind=='owner':
                    with mock.patch.object(recovery.os,'geteuid',return_value=os.geteuid()+1):
                        with self.assertRaises(OSError):recovery.remove_owned(packet,inode,owned)
                else:
                    with self.assertRaises(OSError):recovery.remove_owned(packet,inode,owned)
                self.assertTrue(path.exists());self.assertTrue((packet/'manifest.json').exists())

    def test_success_cleans_only_own_packet_but_failed_cas_retains_uncertain_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault,capsule,git,snapshot,digest=self.fixture(Path(tmp));other=vault/'.git/unrelated';other.write_text('Keep')
            module.commit_snapshot(vault,capsule,snapshot,digest,'fixture')
            self.assertFalse(recovery.unresolved(vault/'.git'));self.assertEqual(other.read_text(),'Keep')
        with tempfile.TemporaryDirectory() as tmp:
            vault,capsule,git,snapshot,digest=self.fixture(Path(tmp));real=module.git
            def boundary(repo,*args,**kwargs):
                if args[0]=='update-ref':raise module.SnapshotError('InjectedUnconfirmedRefError')
                return real(repo,*args,**kwargs)
            head=git('rev-parse','HEAD')
            with mock.patch.object(module,'git',side_effect=boundary):
                with self.assertRaises(module.SnapshotError):module.commit_snapshot(vault,capsule,snapshot,digest,'fixture')
            self.assertEqual(git('rev-parse','HEAD'),head);self.assertEqual(len(recovery.unresolved(vault/'.git')),1)

    def test_process_exit_before_and_after_ref_retains_evidence_without_replay(self):
        for moment in ['before-ref','after-ref']:
            with self.subTest(moment=moment),tempfile.TemporaryDirectory() as tmp:
                vault,capsule,git,snapshot,digest=self.fixture(Path(tmp));head=git('rev-parse','HEAD');index=(vault/'.git/index').read_bytes()
                code="""import os,sys
sys.path.insert(0,sys.argv[1])
import refresh_commit as m
real=m.git
def boundary(repo,*args,**kwargs):
    if args[0]=='update-ref' and sys.argv[6]=='before-ref':os._exit(71)
    result=real(repo,*args,**kwargs)
    if args[0]=='update-ref' and sys.argv[6]=='after-ref':os._exit(72)
    return result
m.git=boundary
m.commit_snapshot(sys.argv[2],sys.argv[3],sys.argv[4],sys.argv[5],'fixture crash')
"""
                result=subprocess.run([os.sys.executable,'-c',code,str(prior.EXEC),str(vault),str(capsule),str(snapshot),digest,moment],capture_output=True,text=True)
                self.assertEqual(result.returncode,71 if moment=='before-ref' else 72,result.stderr)
                self.assertEqual(len(recovery.unresolved(vault/'.git')),1);self.assertEqual((vault/'.git/index').read_bytes(),index)
                if moment=='before-ref':self.assertEqual(git('rev-parse','HEAD'),head)
                else:self.assertNotEqual(git('rev-parse','HEAD'),head)
                self.assertTrue((vault/'.git/index.lock').exists())
                before=capsule.read_bytes();result=prior.prior.RefreshProjectMarkerTests().refresh(vault)
                self.assertNotEqual(result.returncode,0);self.assertIn('UNRESOLVED',result.stderr);self.assertEqual(capsule.read_bytes(),before)


if __name__=='__main__':unittest.main()
