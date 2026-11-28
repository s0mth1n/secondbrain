"""Graph-health analysis depends only on supplied graph, not another DB open."""
import importlib.util,sqlite3,tempfile,unittest
from pathlib import Path
from unittest import mock
E=Path(__file__).resolve().parents[1]/'execution'
s=importlib.util.spec_from_file_location('pure_health',E/'graph-health.py');health=importlib.util.module_from_spec(s);s.loader.exec_module(health)
class GraphHealthAnalysisTests(unittest.TestCase):
 def run_analysis(self):return health.analyse(['brain/a.md','brain/b.md'],[('brain/a.md','brain/b.md','references')],knowledge_only=True,drop_boilerplate=True,nswap=1,iters=1)
 def test_missing_db_is_not_created_by_in_memory_analysis(self):
  with tempfile.TemporaryDirectory() as t:
   db=Path(t)/'not-created.db'
   with mock.patch.object(health,'DB',db):result=self.run_analysis()
   self.assertFalse(db.exists());self.assertEqual((result['nodes'],result['edges_unique']),(2,1))
 def test_unavailable_db_does_not_fail_analysis_or_attempt_connect(self):
  with mock.patch.object(health.sqlite3,'connect',side_effect=sqlite3.OperationalError('unavailable')) as connect:
   result=self.run_analysis()
  connect.assert_not_called();self.assertEqual(result['sources'],['brain/a.md']);self.assertEqual(result['sinks'],['brain/b.md'])
if __name__=='__main__':unittest.main()
