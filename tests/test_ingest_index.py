"""INDEX preflight and exact link insertion before/after new ingest output."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
spec=importlib.util.spec_from_file_location('ingest_index',EXEC/'ingest_index.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class IngestIndexTests(unittest.TestCase):
    def fixture(self,base,text,name='demo'):
        vault=base/'vault';repo=base/name;repo.mkdir();vault.mkdir()
        (vault/'INDEX.md').write_bytes(text)
        return vault,repo

    def run_ingest(self,vault,repo):
        return subprocess.run(['bash',str(EXEC/'ingest-project.sh'),str(repo)],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),capture_output=True,text=True,timeout=5)

    def generator(self,vault,body='print("# Repomap for: demo\\nMapMarker")'):
        (vault/'.venv/bin').mkdir(parents=True)
        (vault/'.venv/bin/python3').symlink_to('/usr/bin/python3')
        (vault/'execution').mkdir()
        (vault/'execution/repomap.py').write_text(body)

    def test_missing_duplicate_or_fenced_heading_refuses_before_setup(self):
        for text in [b'# Index\n',b'## Active Projects\n## Active Projects\n',b'```md\n## Active Projects\n```\n',b'~~~md\n## Active Projects\n~~~\n',b'### Active Projects\n',b'## Active Projects extra\n',b'\xff\n## Active Projects\n']:
            with self.subTest(text=text),tempfile.TemporaryDirectory() as tmp:
                vault,repo=self.fixture(Path(tmp),text)
                p=self.run_ingest(vault,repo)
                self.assertEqual(p.returncode,2,p.stderr)
                self.assertEqual((vault/'INDEX.md').read_bytes(),text)
                self.assertEqual(sorted(x.name for x in vault.iterdir()),['INDEX.md'])
                self.assertEqual(list(repo.iterdir()),[])

    def test_literal_names_crlf_and_successful_index_write(self):
        for name in ['demo','space . dot','name&semi;plus+']:
            with self.subTest(name=name),tempfile.TemporaryDirectory() as tmp:
                before=b'# Index\r\n## Active Projects\r\n- [[existing]]\r\n## Other\r\nTailMarker\r\n'
                vault,repo=self.fixture(Path(tmp),before,name);self.generator(vault)
                p=self.run_ingest(vault,repo);self.assertEqual(p.returncode,0,p.stderr)
                expected=before.replace(b'## Active Projects\r\n',('## Active Projects\r\n- [[context/projects/'+name+'.md]] - auto-ingested project\r\n').encode())
                self.assertEqual((vault/'INDEX.md').read_bytes(),expected)
                self.assertIn('Added to INDEX.md',p.stdout)
                self.assertEqual((vault/'context/projects'/f'{name}.md').stat().st_mode & 0o777,0o600)

    def test_literal_matching_requires_target_section_and_unfenced_item(self):
        for value in ['## Active Projects\n- [[context/projects/demo.md]] - existing\n', '## Active Projects\n- [[context/projects/demoXmd]]\n', '## Other\n- [[context/projects/demo.md]]\n## Active Projects\n', '## Active Projects\n```md\n- [[context/projects/demo.md]]\n## Fake\n```\n']:
            with self.subTest(value=value):
                first,added=module.index_content(value.encode(),'demo')
                second,again=module.index_content(first,'demo')
                self.assertEqual(first,second);self.assertFalse(again)
                self.assertEqual(added,'existing' not in value)

    def test_heading_without_final_newline_gets_usable_item(self):
        result,added=module.index_content(b'# Index\n## Active Projects','demo')
        self.assertTrue(added);self.assertEqual(result,b'# Index\n## Active Projects\n- [[context/projects/demo.md]] - auto-ingested project\n')

    def test_heading_removed_during_generation_fails_explicitly_without_anchors(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault,repo=self.fixture(Path(tmp),b'# Index\n## Active Projects\n')
            self.generator(vault,'from pathlib import Path\nPath(__file__).parents[1].joinpath("INDEX.md").write_text("# Changed\\n")\nprint("MapMarker")')
            p=self.run_ingest(vault,repo)
            self.assertEqual(p.returncode,2,p.stderr)
            self.assertIn('No rollback performed',p.stderr)
            self.assertTrue((vault/'context/projects/demo.md').exists())
            self.assertFalse((repo/'.agents').exists())
            self.assertNotIn('Added to INDEX.md',p.stdout)


if __name__ == '__main__':unittest.main()
