"""Audit refuses nonregular candidates before any blocking text read."""
from pathlib import Path
import os,socket,subprocess,tempfile,unittest
E=Path(__file__).resolve().parents[1]/'execution'
class AuditSpecialFileTests(unittest.TestCase):
 def test_fifo_directory_socket_refuse_and_regular_symlink_reads(self):
  for kind in ('fifo','directory','socket','symlink-fifo','symlink-regular'):
   with self.subTest(kind=kind),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);brain=root/'brain';brain.mkdir();p=brain/'candidate.md';sock=None
    if kind=='fifo':os.mkfifo(p)
    elif kind=='directory':p.mkdir()
    elif kind=='socket':sock=socket.socket(socket.AF_UNIX);sock.bind(str(p))
    elif kind=='symlink-fifo':os.mkfifo(root/'pipe');p.symlink_to(root/'pipe')
    else:(root/'text').write_text('---\ntitle: A\n---\nbody');p.symlink_to(root/'text')
    try:x=subprocess.run(['bash',str(E/'audit-edges.sh'),str(brain)],capture_output=True,text=True,timeout=5)
    finally:
     if sock:sock.close()
    self.assertEqual(x.returncode,0 if kind=='symlink-regular' else 2,x.stderr)
    if kind=='symlink-regular':self.assertIn('[OK]',x.stdout);self.assertEqual(x.stderr,'')
    else:self.assertEqual(x.stdout,'');self.assertIn('Edge audit incomplete:',x.stderr);self.assertNotIn('Traceback',x.stderr)
if __name__=='__main__':unittest.main()
