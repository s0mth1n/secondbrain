"""Preserve loose flat alignment; isolate explicit child-container bodies."""
import importlib.util
import itertools
from pathlib import Path
import unittest
E=Path(__file__).resolve().parents[1]/'execution'
def load(path,name):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
idx=load(E/'indexer.py','loose_alignment_indexer')
def edges(fm):return idx.parse_note_metadata('---\n'+fm+'\n---\nBody','brain/notes/n.md')[-1]

class LooseAlignmentTests(unittest.TestCase):
 def test_flat_legacy_alignment_grid_and_mixed_siblings(self):
  for d,g,c in itertools.product((0,1,2,4),(1,2,3,4),range(1,10)):
   fm='links:\n'+' '*d+'-'+' '*g+'target: a\n'+' '*c+'rel: x\n'+' '*d+'-'+' '*g+'target: b\n'+' '*c+'rel: y'
   self.assertEqual(edges(fm),[{'target':'a','rel':'x'},{'target':'b','rel':'y'}],(d,g,c))
  for fm in ('links:\n- target: a\n  - target: b','links:\n  - [[a]]\n    - [[b]]','links:\n-  target: a\n  rel: x','links:\n- target: a\n\trel: x'):
   self.assertTrue(edges(fm))

 def test_child_boundaries_override_loose_alignment_then_resume(self):
  for indent in (0,1,2,4):
   for key in ('meta:', 'examples: # note', 'details: |', '"nested":', "'nested':"):
    for nested in ('rel: false','target: false','- target: false','- [[false]]','source: false'):
     fm='links:\n'+' '*indent+'- target: a\n'+' '*(indent+2)+'rel: supports\n'+' '*(indent+2)+key+'\n'+' '*(indent+3)+nested+'\n'+' '*indent+'- target: b\n'+' '*(indent+1)+'rel: references'
     self.assertEqual(edges(fm),[{'target':'a','rel':'supports'},{'target':'b','rel':'references'}],(indent,key,nested))

 def test_initial_child_container_cannot_expose_deeper_target(self):
  fm='links:\n  - target: a\n    rel: supports\n  - metadata:\n      target: false\n      rel: supersedes\n  - target: b\n    rel: references'
  self.assertEqual(edges(fm),[{'target':'a','rel':'supports'},{'target':'b','rel':'references'}])

if __name__=='__main__':unittest.main()
