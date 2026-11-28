"""Existing edge provenance scalars survive leading mapping-key position."""
import itertools
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
E=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(E))
import indexer

class IndexLeadingProvenanceTests(unittest.TestCase):
    def test_all_existing_field_orders_preserve_complete_edge_record(self):
        for source_key in ('source','source_id'):
            fields=['target: one','rel: references',source_key+': evidence-17','valid_from: 2026-11-01','confidence: 0.75']
            for order in itertools.permutations(fields):
                fm='links:\n  - '+order[0]+'\n'+''.join('    '+field+'\n' for field in order[1:])
                actual=indexer.parse_note_metadata('---\n'+fm+'---\nBody','brain/notes/n.md')[-1]
                self.assertEqual(actual,[{'target':'one','rel':'references','source':'evidence-17','valid_from':'2026-11-01','confidence':0.75}],order)

    def test_initial_provenance_fields_survive_actual_rebuild(self):
        fields=['source: evidence','source_id: evidence','valid_from: 2026-11-01','confidence: 0.75']
        for initial in fields:
            with self.subTest(initial=initial),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
                (d/'target.md').write_text('---\ntitle: Target\n---\nBody')
                rest=['target: brain/notes/target.md','rel: references']
                if not initial.startswith(('source:', 'source_id:')):rest.append('source: evidence')
                if not initial.startswith('valid_from:'):rest.append('valid_from: 2026-11-01')
                if not initial.startswith('confidence:'):rest.append('confidence: 0.75')
                raw='---\nlinks:\n  - '+initial+'\n'+''.join('    '+field+'\n' for field in rest)+'---\nBody'
                p=d/'source.md';p.write_text(raw)
                subprocess.run([sys.executable,str(E/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
                with sqlite3.connect(root/'.secondbrain/vault.fts5.db') as conn:
                    self.assertEqual(conn.execute('SELECT source_id,valid_from,confidence FROM edges WHERE source_path=?',('brain/notes/source.md',)).fetchall(),[('evidence','2026-11-01',0.75)])
                self.assertEqual(p.read_text(),raw)

if __name__=='__main__':unittest.main()
