"""Chunk scanner agrees with a simple whole-input physical-line oracle."""
from pathlib import Path
import io
import random
import sys
import unittest
E=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(E))
import indexer
import store

def oracle(raw):
 start=0;opened=None
 for line in raw.split('\n'):
  end=start+len(line)
  value=line[1:] if start==0 and line.startswith('\ufeff') else line
  if opened is None:
   if value.rstrip(' \t')=='---':opened=end+(end<len(raw))
   elif value.strip(' \t'):return None
  elif value.rstrip(' \t')=='---':return raw[:2048][opened:start]
  start=end+1
 return None

class ChunkIdentityTests(unittest.TestCase):
 def test_boundaries_and_random_lines(self):
  random.seed(238)
  for i in range(12000):
   raw=random.choice(['---\n','\ufeff---\n','\n \t\n---\n','--- \t\n','text\n','---x\n'])+'wiki_key: early\n'
   raw+=''.join(random.choice(['x','-',' ','\t','\n','---\n','---x\n','\ufeff'])*random.choice([1,2,3,4093,4095,4096,4097,8191]) for _ in range(random.randrange(1,5)))
   raw+=random.choice(['\n---\nbody','\n---','\n--- \t','\n---x\n',''])
   expected=oracle(raw)
   self.assertEqual(indexer._opening_identity_head(io.StringIO(raw)),expected,i)
   self.assertEqual(store._opening_identity_head(io.StringIO(raw)),expected,i)
 def test_chunk_read_requests_are_bounded(self):
  class Bounded(io.StringIO):
   def read(self,size=-1):
    self_size=size
    if not 0<=self_size<=4096:raise AssertionError(self_size)
    return super().read(size)
   def readline(self,size=-1):
    if not 0<=size<=4096:raise AssertionError(size)
    return super().readline(size)
  raw='---\nwiki_key: early\n'+('line\n'*50000)+'---\n'
  self.assertIn('wiki_key: early',indexer._opening_identity_head(Bounded(raw)))

if __name__=='__main__':unittest.main()
