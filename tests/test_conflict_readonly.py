"""Conflict audit never creates a missing database and closes failed reads."""
import importlib.util,sqlite3,tempfile,unittest
from pathlib import Path
from unittest import mock
E=Path(__file__).resolve().parents[1]/'execution'
s=importlib.util.spec_from_file_location('readonly_conflicts',E/'conflicts.py');audit=importlib.util.module_from_spec(s);s.loader.exec_module(audit)
class ConflictReadonlyTests(unittest.TestCase):
 def test_missing_direct_api_database_is_not_created(self):
  with tempfile.TemporaryDirectory() as t:
   db=Path(t)/'not-created.db'
   with self.assertRaises(sqlite3.OperationalError):audit.audit(str(db))
   self.assertFalse(db.exists())
 def test_query_error_and_interrupt_close_connection(self):
  for at in (1,2):
   for error in (sqlite3.OperationalError('refused'),KeyboardInterrupt()):
    with self.subTest(at=at,error=type(error).__name__):
     c=mock.MagicMock();count=0
     def execute(*a,**k):
      nonlocal count
      count+=1
      if count==at:raise error
      cur=mock.MagicMock();cur.__iter__.return_value=iter([]);return cur
     c.execute.side_effect=execute
     with mock.patch.object(audit.sqlite3,'connect',return_value=c):
      with self.assertRaises(type(error)) as caught:audit.audit('/unused')
     self.assertIs(caught.exception,error);c.close.assert_called_once()
 def test_uri_special_filename_and_normal_result(self):
  with tempfile.TemporaryDirectory() as t:
   db=Path(t)/'graph ?# vault.db'
   with sqlite3.connect(db) as c:c.executescript('CREATE TABLE nodes(path TEXT,title TEXT,truth_state TEXT);CREATE TABLE edges(source_path TEXT,target_path TEXT,rel TEXT);')
   before=db.read_bytes();self.assertEqual(audit.audit(str(db)),([],[]));self.assertEqual(db.read_bytes(),before)
if __name__=='__main__':unittest.main()
