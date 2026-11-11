"""Synthetic plugin replacement failures must not activate partial output."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import harness


class AdapterInstallRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.vault = self.root/'vault'; self.vault.mkdir()
        self.target = self.root/'plugins'; self.target.mkdir()
        self.dest = self.target/'secondbrain'
        self.dest.mkdir(); (self.dest/'__init__.py').write_text('KNOWN WORKING')

    def tearDown(self):
        self.tmp.cleanup()

    def install(self, name='hermes'):
        return harness.install(name, str(self.vault), apply=True,
                               target=str(self.target), experimental=name=='antigravity')

    def test_partial_render_failure_leaves_original_active(self):
        for name in ('hermes', 'antigravity'):
            with self.subTest(name=name):
                def fail_render(_, out, vault):
                    (Path(out)/'__init__.py').write_text('PARTIAL')
                    raise OSError('injected rendering failure')
                with mock.patch.object(harness, 'render_adapter', side_effect=fail_render):
                    with self.assertRaisesRegex(OSError, 'rendering failure'):
                        self.install(name)
                self.assertEqual((self.dest/'__init__.py').read_text(), 'KNOWN WORKING')
                self.assertFalse(list(self.target.glob('secondbrain.bak-*')))
                self.assertFalse(list(self.target.glob('.secondbrain-stage-*')))

    def test_publish_failure_restores_original(self):
        real = os.replace
        def fail_publish(src, dest):
            if Path(src).name.startswith('.secondbrain-stage-'):
                raise OSError('injected publishing failure')
            return real(src, dest)
        with mock.patch.object(harness.os, 'replace', side_effect=fail_publish):
            with self.assertRaisesRegex(OSError, 'publishing failure'):
                self.install()
        self.assertEqual((self.dest/'__init__.py').read_text(), 'KNOWN WORKING')
        self.assertFalse(list(self.target.glob('.secondbrain-stage-*')))
        self.assertFalse(list(self.target.glob('secondbrain.bak-*')))

    def test_failed_rollback_retains_named_recovery_copy(self):
        real = os.replace
        def fail(src, dest):
            if Path(src).name.startswith(('.secondbrain-stage-', 'secondbrain.bak-')):
                raise OSError('injected failure')
            return real(src, dest)
        with mock.patch.object(harness.os, 'replace', side_effect=fail):
            with self.assertRaisesRegex(RuntimeError, 'previous adapter remains at') as error:
                self.install()
        backups = list(self.target.glob('secondbrain.bak-*'))
        self.assertEqual(len(backups), 1)
        self.assertIn(str(backups[0]), str(error.exception))
        self.assertEqual((backups[0]/'__init__.py').read_text(), 'KNOWN WORKING')
        self.assertFalse(list(self.target.glob('.secondbrain-stage-*')))

    def test_success_retains_distinct_backups_for_repeated_installs(self):
        self.install(); first = (self.dest/'__init__.py').read_bytes()
        self.install()
        backups = list(self.target.glob('secondbrain.bak-*'))
        self.assertEqual(len(backups), 2)
        self.assertEqual({(p/'__init__.py').read_bytes() for p in backups},
                         {b'KNOWN WORKING', first})
        self.assertEqual((self.dest/'__init__.py').read_bytes(), first)
        self.assertFalse(list(self.target.glob('.secondbrain-stage-*')))

    def test_first_install_failure_leaves_no_partial_destination(self):
        import shutil
        shutil.rmtree(self.dest)
        with mock.patch.object(harness, 'render_adapter', side_effect=OSError('injected')):
            with self.assertRaises(OSError): self.install()
        self.assertFalse(self.dest.exists())
        self.assertFalse(list(self.target.glob('.secondbrain-stage-*')))

    def test_symlink_and_non_directory_destination_refused(self):
        import shutil
        shutil.rmtree(self.dest)
        outside = self.root/'outside'; outside.mkdir()
        (outside/'sentinel').write_text('UNCHANGED')
        for kind in ('symlink', 'dangling', 'file'):
            with self.subTest(kind=kind):
                if kind == 'file': self.dest.write_text('UNCHANGED')
                else: self.dest.symlink_to(outside if kind == 'symlink' else self.root/'missing')
                try:
                    with self.assertRaisesRegex(ValueError, 'regular directory'):
                        self.install()
                    self.assertEqual((outside/'sentinel').read_text(), 'UNCHANGED')
                    self.assertFalse(list(self.target.glob('.secondbrain-stage-*')))
                finally: self.dest.unlink()

    def test_symlink_install_lock_refused(self):
        outside = self.root/'outside-lock'; outside.write_text('UNCHANGED')
        (self.target/'.secondbrain-install.lock').symlink_to(outside)
        with self.assertRaises(OSError): self.install()
        self.assertEqual(outside.read_text(), 'UNCHANGED')
        self.assertEqual((self.dest/'__init__.py').read_text(), 'KNOWN WORKING')

    def test_antigravity_success_stays_relocatable(self):
        self.install('antigravity')
        self.assertTrue((self.dest/'plugin.json').is_file())
        self.assertEqual(self.dest.stat().st_mode & 0o777, 0o700)
        for p in self.dest.rglob('*'):
            if p.is_file():
                self.assertNotIn('.secondbrain-stage-', p.read_text())

    def test_concurrent_installers_serialize_publication(self):
        import subprocess
        import time
        ready = self.root/'ready'; release = self.root/'release'
        worker = r"""
import sys,time
from pathlib import Path
sys.path.insert(0,sys.argv[1]);import harness
ready,release=Path(sys.argv[4]),Path(sys.argv[5])
def render(name,out,vault):
 (Path(out)/'__init__.py').write_text(sys.argv[6])
 ready.touch()
 deadline=time.monotonic()+10
 while not release.exists():
  if time.monotonic()>deadline:raise RuntimeError('test release timeout')
  time.sleep(.005)
harness.render_adapter=render
harness.install('hermes',sys.argv[2],apply=True,target=sys.argv[3])
"""
        args = [sys.executable, '-c', worker, str(EXEC), str(self.vault), str(self.target)]
        first = subprocess.Popen(args+[str(ready), str(release), 'FIRST'], stderr=subprocess.PIPE)
        second = None
        ready2 = self.root/'ready2'
        try:
            deadline = time.monotonic()+10
            while not ready.exists():
                if time.monotonic()>deadline: self.fail('first installer did not render')
                time.sleep(.005)
            second = subprocess.Popen(args+[str(ready2), str(release), 'SECOND'], stderr=subprocess.PIPE)
            time.sleep(.1)
            self.assertFalse(ready2.exists())
            self.assertEqual((self.dest/'__init__.py').read_text(), 'KNOWN WORKING')
            release.touch()
            for proc in (first, second):
                _, error = proc.communicate(timeout=10)
                self.assertEqual(proc.returncode, 0, error)
            self.assertEqual((self.dest/'__init__.py').read_text(), 'SECOND')
            self.assertEqual({(p/'__init__.py').read_text() for p in self.target.glob('secondbrain.bak-*')},
                             {'KNOWN WORKING', 'FIRST'})
        finally:
            for proc in (first, second):
                if proc is not None and proc.poll() is None:
                    proc.kill(); proc.wait()

    def test_dry_run_has_no_filesystem_side_effects(self):
        before = set(self.target.iterdir())
        result = harness.install('hermes', str(self.vault), apply=False, target=str(self.target))
        self.assertFalse(result['applied'])
        self.assertEqual(set(self.target.iterdir()), before)


if __name__ == '__main__':
    unittest.main()
