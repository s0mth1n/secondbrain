"""Fail closed on comment boundaries and unsupported wikilink project names."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import test_ingest_index as prior

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class IngestIndexBoundaryTests(unittest.TestCase):
    def test_comment_only_uncertain_or_missing_visible_heading_refuses_before_setup(self):
        for text in ['<!--\n## Active Projects\n-->\n','<!--\n## Active Projects\n','<!-- nested <!-- -->\n## Active Projects\n','-->\n## Active Projects\n','## Active Projects\n<!-- unclosed\n']:
            with self.subTest(text=text),tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp);vault=base/'vault';vault.mkdir();repo=base/'demo';repo.mkdir()
                (vault/'INDEX.md').write_text(text)
                result=subprocess.run(['bash',str(EXEC/'ingest-project.sh'),str(repo)],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),text=True,capture_output=True,timeout=5)
                self.assertEqual(result.returncode,2,result.stderr)
                self.assertEqual((vault/'INDEX.md').read_text(),text)
                self.assertEqual(sorted(x.name for x in vault.iterdir()),['INDEX.md'])
                self.assertEqual(list(repo.iterdir()),[])

    def test_real_heading_and_commented_decoys_allow_only_visible_insertion(self):
        for text in ['<!--\n## Active Projects\n-->\n## Active Projects\n','## Active Projects\n<!--\n- [[context/projects/demo.md]]\n## Other\n-->\nTailMarker\n', '```html\n<!--\n```\n## Active Projects\n']:
            with self.subTest(text=text):
                result,added=prior.module.index_content(text.encode(),'demo')
                self.assertTrue(added)
                self.assertIn(b'## Active Projects\n- [[context/projects/demo.md]] - auto-ingested project\n',result)
                self.assertEqual(prior.module.index_content(result,'demo'),(result,False))

    def test_unsupported_names_refuse_before_output(self):
        for name in ['a|b','a#b','a^b','a\\b',' a','a ']:
            with self.subTest(name=name),tempfile.TemporaryDirectory() as tmp:
                vault,repo=prior.IngestIndexTests().fixture(Path(tmp),b'## Active Projects\n',name)
                result=prior.IngestIndexTests().run_ingest(vault,repo)
                self.assertEqual(result.returncode,2,result.stderr)
                self.assertEqual(sorted(x.name for x in vault.iterdir()),['INDEX.md'])
                self.assertEqual(list(repo.iterdir()),[])

    def test_supported_index_links_resolve_exactly_through_actual_consumers(self):
        helper=prior.IngestIndexTests()
        for name in ['demo','space . dot','name&semi;plus+','naïve','-dash']:
            with self.subTest(name=name),tempfile.TemporaryDirectory() as tmp:
                vault,repo=helper.fixture(Path(tmp),b'## Active Projects\n',name);helper.generator(vault)
                result=helper.run_ingest(vault,repo);self.assertEqual(result.returncode,0,result.stderr)
                extracted=subprocess.run(['bash',str(EXEC/'extract-wikilinks.sh'),str(vault/'INDEX.md'),'simple'],check=True,text=True,capture_output=True).stdout.splitlines()
                self.assertEqual(extracted,[f'context/projects/{name}.md'])
                resolved=subprocess.run(['bash',str(EXEC/'resolve-wikilink.sh'),extracted[0],str(vault)],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),text=True,capture_output=True,timeout=5)
                self.assertEqual(resolved.returncode,0,resolved.stderr)
                self.assertEqual(Path(resolved.stdout.strip()),vault/'context/projects'/f'{name}.md')


if __name__ == '__main__':unittest.main()
