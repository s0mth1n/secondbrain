"""Missing indexed truth-state is unknown, never invented active status."""
import importlib.util
from pathlib import Path
import sqlite3
import os
import subprocess
import sys
import tempfile
import json
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('lineage_state',EXEC/'lineage.py')
lineage=importlib.util.module_from_spec(spec);spec.loader.exec_module(lineage)

class LineageEmptyStateTests(unittest.TestCase):
    def test_empty_and_null_root_and_endpoints_never_active(self):
        conn=sqlite3.connect(':memory:');self.addCleanup(conn.close)
        conn.executescript('CREATE TABLE nodes(path TEXT PRIMARY KEY,title TEXT,type TEXT,truth_state TEXT,stale_after TEXT); CREATE TABLE edges(source_path TEXT,rel TEXT,target_path TEXT);')
        for path,state in [('brain/empty.md',''),('brain/null.md',None),('brain/active.md','active'),('brain/custom.md','custom')]:conn.execute('INSERT INTO nodes VALUES(?,?,?,?,?)',(path,path,'note',state,''))
        conn.execute('INSERT INTO edges VALUES(?,?,?)',('brain/empty.md','references','brain/null.md'))
        conn.execute('INSERT INTO edges VALUES(?,?,?)',('brain/active.md','references','brain/empty.md'))
        for path in ['brain/empty.md','brain/null.md']:
            self.assertEqual(lineage.get_node_metadata(conn,path)['truth_state'],'unknown')
        self.assertEqual(lineage.get_node_metadata(conn,'brain/active.md')['truth_state'],'active')
        self.assertEqual(lineage.get_node_metadata(conn,'brain/custom.md')['truth_state'],'custom')
        nodes,edges,root=lineage.trace_graph(conn,'brain/empty.md')
        text=lineage.format_tree(nodes,edges,root);self.assertIn('Root: brain/empty.md [UNKNOWN]',text);self.assertIn('brain/null.md [UNKNOWN]',text)
        mermaid=lineage.format_mermaid(nodes,edges,root)
        # Only the genuinely active indexed endpoint receives active styling.
        self.assertEqual(sum(line.strip().startswith('class n') and line.strip().endswith(' active;') for line in mermaid.splitlines()),1)

    def test_real_index_explicit_empty_vs_omitted_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain';d.mkdir()
            (d/'empty.md').write_text('---\ntitle: EmptyState\ntruth_state: ""\nlinks:\n  - target: default\n---\nEvidence')
            (d/'default.md').write_text('---\ntitle: DefaultState\n---\nEvidence')
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            db=root/'.secondbrain/vault.fts5.db';before=db.read_bytes()
            r=subprocess.run([sys.executable,str(EXEC/'lineage.py'),'brain/empty.md','--json'],env=dict(os.environ,SECOND_BRAIN_DIR=tmp),text=True,capture_output=True)
            self.assertEqual(r.returncode,0,r.stderr)
            data=json.loads(r.stdout)
            self.assertEqual(data['nodes']['brain/empty.md']['truth_state'],'unknown')
            self.assertEqual(data['nodes']['brain/default.md']['truth_state'],'active')
            self.assertEqual(db.read_bytes(),before)

if __name__=='__main__':unittest.main()
