"""Accepted ingestion names must not alter INDEX grammar or line boundaries."""
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest
import test_ingest_index as prior

EXEC=Path(__file__).resolve().parents[1]/'execution'


class IngestNameBoundaryTests(unittest.TestCase):
    def test_refuses_comment_tokens_controls_and_unicode_line_separators_unchanged(self):
        names=['a<!--b','a-->b','a<!--b-->c']+['a'+chr(c)+'b' for c in list(range(1,32))+list(range(127,160))+[0x2028,0x2029]]
        for name in names:
            with self.subTest(name=name),tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp);helper=prior.IngestIndexTests();vault,repo=helper.fixture(base,b'## Active Projects\n',name)
                def snapshot():
                    result={}
                    for p in [base,*base.rglob('*')]:
                        st=p.lstat()
                        result[str(p.relative_to(base))]=(st.st_mode,st.st_ino,st.st_size,st.st_mtime_ns,p.read_bytes() if stat.S_ISREG(st.st_mode) else None)
                    return result
                before=snapshot();p=helper.run_ingest(vault,repo)
                self.assertEqual(p.returncode,2,p.stderr)
                self.assertEqual(snapshot(),before)
                self.assertIn('cannot be represented',p.stderr)

    def test_supported_names_consumer_roundtrip_and_second_ingest(self):
        names=['demo','a b  c','naïve','-dash','a&b','a%20b','a`b','a*b*','a_b_','a<b>','a!b','a(b)','a{b}','a:b','a$b','a~~~b',"a'b",'a"b','a=b','a.b.c','日本語','a```b']
        for name in names:
            with self.subTest(name=name),tempfile.TemporaryDirectory() as tmp:
                base=Path(tmp);helper=prior.IngestIndexTests();vault,repo=helper.fixture(base,b'## Active Projects\n',name);helper.generator(vault)
                first=helper.run_ingest(vault,repo);self.assertEqual(first.returncode,0,first.stderr)
                second=base/'second';second.mkdir()
                again=helper.run_ingest(vault,second);self.assertEqual(again.returncode,0,again.stderr)
                extracted=subprocess.run(['bash',str(EXEC/'extract-wikilinks.sh'),str(vault/'INDEX.md'),'simple'],check=True,text=True,capture_output=True).stdout.splitlines()
                self.assertEqual(extracted,['context/projects/second.md',f'context/projects/{name}.md'])
                for target,filename in zip(extracted,['second',name]):
                    result=subprocess.run(['bash',str(EXEC/'resolve-wikilink.sh'),target,str(vault)],env=dict(os.environ,SECOND_BRAIN_DIR=str(vault)),text=True,capture_output=True,timeout=5)
                    self.assertEqual(result.returncode,0,result.stderr)
                    self.assertEqual(Path(result.stdout.strip()),vault/'context/projects'/f'{filename}.md')


if __name__ == '__main__':unittest.main()
