"""Read-only heat connections are closed even when querying fails or is interrupted."""
import importlib.util,sqlite3,tempfile,unittest
from pathlib import Path
from unittest import mock
E=Path(__file__).resolve().parents[1]/'execution'
s=importlib.util.spec_from_file_location('cleanup_heat',E/'heat.py');heat=importlib.util.module_from_spec(s);s.loader.exec_module(heat)
class HeatCleanupTests(unittest.TestCase):
 def test_every_query_failure_closes_and_preserves_error(self):
  for at in range(1,5):
   for error in (sqlite3.OperationalError('query refused'),KeyboardInterrupt()):
    with self.subTest(at=at,error=type(error).__name__):
     conn=mock.MagicMock();calls=0
     def execute(*a,**kw):
      nonlocal calls
      calls+=1
      if calls==at:raise error
      cur=mock.MagicMock();cur.fetchone.return_value=(1,);cur.fetchall.return_value=[];return cur
     conn.execute.side_effect=execute
     with mock.patch.object(heat.sqlite3,'connect',return_value=conn):
      with self.assertRaises(type(error)) as caught:heat.report('/unused',30,10)
     self.assertIs(caught.exception,error);conn.close.assert_called_once()
 def test_normal_and_no_log_close_once(self):
  for has_log in (False,True):
   with self.subTest(has_log=has_log):
    conn=mock.MagicMock();conn.execute.return_value.fetchone.return_value=(1,) if has_log else None;conn.execute.return_value.fetchall.return_value=[]
    with mock.patch.object(heat.sqlite3,'connect',return_value=conn):heat.report('/unused',30,10)
    conn.close.assert_called_once()
if __name__=='__main__':unittest.main()
