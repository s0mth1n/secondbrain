"""Plain metadata keys with spaces/dots still introduce nested child regions."""
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(E))
import indexer

class ChildKeyShapesTests(unittest.TestCase):
 def test_space_dot_unicode_key_children_not_edges_or_overwrites(self):
  for key in ('extra notes','meta.data','métadonnées','项目 说明'):
   for initial in (False,True):
    with self.subTest(key=key,initial=initial):
     fm='links:\n  - target: one\n    rel: supports\n'
     fm+=('  - '+key+':\n' if initial else '    '+key+':\n')+'      target: false\n      rel: supersedes\n  - target: two\n    rel: references'
     self.assertEqual(indexer.parse_note_metadata('---\n'+fm+'\n---\nBody','brain/notes/n.md')[-1],[{'target':'one','rel':'supports'},{'target':'two','rel':'references'}])

 def test_actual_rebuild_space_key_retains_parent_and_source_bytes(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
   raw='---\nlinks:\n  - target: brain/notes/one.md\n    rel: supports\n    meta.data notes:\n      target: brain/notes/false.md\n      rel: supersedes\n---\nBody'
   p=d/'source.md';p.write_text(raw)
   for name in ('one','false'):(d/(name+'.md')).write_text('---\ntitle: '+name+'\n---\nBody')
   subprocess.run([sys.executable,str(E/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
   with sqlite3.connect(root/'.secondbrain/vault.fts5.db') as conn:
    self.assertEqual(conn.execute('SELECT target_path,rel FROM edges WHERE source_path=?',('brain/notes/source.md',)).fetchall(),[('brain/notes/one.md','supports')])
   self.assertEqual(p.read_text(),raw)

if __name__=='__main__':unittest.main()
