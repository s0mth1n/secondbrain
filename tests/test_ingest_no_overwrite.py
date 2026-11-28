"""Ingest must never replace an existing capsule, even when generation fails."""
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class IngestNoOverwriteTests(unittest.TestCase):
    def test_existing_file_directory_and_symlink_refuse_before_setup_or_writes(self):
        for kind in ['regular','directory','symlink','dangling','fifo']:
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp);vault = base / 'vault';repo = base / 'demo';repo.mkdir()
                (vault / 'context/projects').mkdir(parents=True)
                dest = vault / 'context/projects/demo.md'
                outside = base / 'outside.md';outside.write_bytes(b'OutsideMarker')
                if kind=='regular':dest.write_bytes(b'CuratedMarker\r\n')
                elif kind=='directory':dest.mkdir()
                elif kind=='symlink':dest.symlink_to(outside)
                elif kind=='dangling':dest.symlink_to(base / 'missing.md')
                else:os.mkfifo(dest)
                def snapshot():
                    result = {}
                    for p in [base,*base.rglob('*')]:
                        st=p.lstat()
                        result[str(p.relative_to(base))]=(st.st_mode,st.st_size,st.st_mtime_ns,st.st_ino,
                            p.read_bytes() if stat.S_ISREG(st.st_mode) else os.readlink(p) if stat.S_ISLNK(st.st_mode) else None)
                    return result
                before=snapshot()
                p=subprocess.run(['bash',str(EXEC / 'ingest-project.sh'),str(repo)],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),capture_output=True,text=True,timeout=3)
                self.assertEqual(p.returncode,2,p.stderr)
                self.assertIn('Capsule already exists',p.stderr)
                self.assertEqual(snapshot(),before)
                self.assertFalse((vault / '.venv').exists())
                self.assertFalse((repo / '.agents').exists())

    def test_failed_generator_does_not_replace_existing_curated_capsule(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);vault=base / 'vault';repo=base / 'demo';repo.mkdir()
            (vault / 'context/projects').mkdir(parents=True)
            (vault / '.venv/bin').mkdir(parents=True)
            (vault / '.venv/bin/python3').symlink_to('/usr/bin/python3')
            (vault / 'execution').mkdir()
            (vault / 'execution/repomap.py').write_text('raise SystemExit(3)')
            dest=vault / 'context/projects/demo.md';dest.write_bytes(b'CuratedMarker\r\n')
            p=subprocess.run(['bash',str(EXEC / 'ingest-project.sh'),str(repo)],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),capture_output=True,text=True,timeout=3)
            self.assertEqual(p.returncode,2,p.stderr)
            self.assertEqual(dest.read_bytes(),b'CuratedMarker\r\n')

    def test_fresh_ingest_still_generates_capsule_with_no_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);vault=base / 'vault';repo=base / 'demo';repo.mkdir()
            (vault / 'context/projects').mkdir(parents=True)
            (vault / '.venv/bin').mkdir(parents=True)
            (vault / '.venv/bin/python3').symlink_to('/usr/bin/python3')
            (vault / 'execution').mkdir()
            (vault / 'execution/repomap.py').write_text('print("# Repomap for: demo\\nGeneratedMarker")')
            (vault / 'INDEX.md').write_text('# Index\n## Active Projects\n')
            p=subprocess.run(['bash',str(EXEC / 'ingest-project.sh'),str(repo)],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),capture_output=True,text=True,timeout=3)
            self.assertEqual(p.returncode,0,p.stderr)
            self.assertIn('GeneratedMarker',(vault / 'context/projects/demo.md').read_text())
            self.assertTrue((repo / '.agents/rules/secondbrain.md').is_file())


if __name__ == '__main__':unittest.main()
