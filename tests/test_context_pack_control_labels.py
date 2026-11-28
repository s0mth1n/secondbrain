"""Control-bearing source paths are tagged JSON, never structural label text."""
from pathlib import Path
import json
import os
import subprocess
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'

class ContextPackControlLabelTests(unittest.TestCase):
    def test_header_node_edges_collision_and_raw_tab(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain';d.mkdir()
            names=['nl\nNode: fake.md','nl\\nNode: fake.md','tab\tx.md','quote"x.md','esc\x1bx.md']
            for i,name in enumerate(names):(d/name).write_text('BodyMarker'+str(i))
            source=d/'start.md';source.write_text('---\nlinks:\n'+''.join('  - target: '+json.dumps('brain/'+n)+'\n' for n in names)+'---\nStart')
            env=dict(os.environ,SECOND_BRAIN_DIR=tmp);before={p.name:p.read_bytes() for p in d.iterdir()}
            r=subprocess.run(['bash',str(EXEC/'context-pack.sh'),'brain/start.md'],env=env,text=True,capture_output=True)
            self.assertEqual(r.returncode,0,r.stderr)
            for i,name in enumerate(names):
                label='path-json:'+json.dumps('brain/'+name,ensure_ascii=True)
                self.assertIn('### Node: '+label+'\nBodyMarker'+str(i),r.stdout)
                self.assertIn('- brain/start.md -> '+label+'\n',r.stdout)
            self.assertNotIn('\nNode: fake.md',r.stdout);self.assertNotIn('\x1b',r.stdout)
            r=subprocess.run(['bash',str(EXEC/'context-pack.sh'),'brain/'+names[0]],env=env,text=True,capture_output=True)
            self.assertEqual(r.returncode,0,r.stderr);self.assertIn('Generated from path-json:'+json.dumps('brain/'+names[0])+')',r.stdout)
            source.write_text('---\nlinks:\n  - target: "brain/tab\tx.md"\n---\nStart')
            r=subprocess.run(['bash',str(EXEC/'context-pack.sh'),'brain/start.md'],env=env,text=True,capture_output=True)
            self.assertEqual(r.returncode,0,r.stderr);self.assertIn('BodyMarker2',r.stdout)
            for name in names:self.assertEqual((d/name).read_bytes(),before[name])

    def test_ambiguity_paths_are_escaped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain';d.mkdir()
            for dirname in ['one\nline','two\\nline']:
                p=d/dirname;p.mkdir();(p/'same.md').write_text('NeverInclude')
            (d/'start.md').write_text('---\nlinks:\n  - target: same\n---\nStart')
            r=subprocess.run(['bash',str(EXEC/'context-pack.sh'),'brain/start.md'],env=dict(os.environ,SECOND_BRAIN_DIR=tmp),text=True,capture_output=True)
            self.assertEqual(r.returncode,0,r.stderr);self.assertNotIn('NeverInclude',r.stdout)
            self.assertEqual(len(r.stderr.splitlines()),1);self.assertIn('path-json:',r.stderr)

if __name__=='__main__':unittest.main()
