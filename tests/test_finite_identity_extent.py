"""Finite raw extent prevents following appends; mutations are explicit errors."""
from pathlib import Path
import io
import inspect
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
E=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(E))
import indexer
import store

class FiniteIdentityTests(unittest.TestCase):
 def test_reader_parity(self):
  def source(name):
   raw=(E/name).read_text()
   return raw[raw.index('class _FiniteIdentityReader'):raw.index('def _opening_identity_head')]
  self.assertEqual(source('indexer.py'),source('store.py'))
 def test_appended_bytes_never_read_and_borrowed_fd_stays_open(self):
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'note';path.write_bytes(b'---\nwiki_key: early\n')
   fd=os.open(path,os.O_RDONLY)
   try:
    size=os.fstat(fd).st_size
    reader=indexer._FiniteIdentityReader(fd,size)
    with path.open('ab') as out:out.write(b'---\n'+b'x'*1000000)
    with io.TextIOWrapper(io.BufferedReader(reader),encoding='utf-8',errors='replace') as text:
     self.assertEqual(text.read(),'---\nwiki_key: early\n')
    self.assertEqual(os.fstat(fd).st_size,size+1000004)
   finally:os.close(fd)
 def test_continuous_append_hook_is_bounded_and_reports_mutation(self):
  for route in ('index','store'):
   with self.subTest(route=route),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);(root/'brain').mkdir();path=root/'brain/n.md'
    path.write_bytes(b'---\nwiki_key: early\npadding: '+b'x'*100000)
    module=indexer if route=='index' else store
    original=os.read;calls=[]
    def growing_read(fd,count):
     calls.append(count)
     with path.open('ab') as out:out.write(b'x'*8192)
     return original(fd,count)
    with patch.object(module.os,'read',growing_read):
     with self.assertRaisesRegex(indexer.IndexReadError if route=='index' else store.ReadUnverifiedError,'changed'):
      if route=='index':indexer.build_slug_map(tmp)
      else:store._read_identity_head(tmp,'brain/n.md')
    self.assertLessEqual(len(calls),14)
    self.assertLessEqual(sum(calls),100100)

if __name__=='__main__':unittest.main()
