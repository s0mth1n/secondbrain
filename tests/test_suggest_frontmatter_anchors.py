"""Frontmatter aliases/anchors identify the existing note, not display text."""
import importlib.util
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
EXEC=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(EXEC))
spec=importlib.util.spec_from_file_location('suggest_fm_anchors',EXEC/'suggest-links.py')
suggest=importlib.util.module_from_spec(spec);spec.loader.exec_module(suggest)

class SuggestFrontmatterAnchorTests(unittest.TestCase):
    def test_list_and_mapping_note_targets(self):
        for target in ['target|Alias','target#Heading','target#Heading|Alias','brain/notes/target.md#^block|Display']:
            for line in ['  - "[['+target+']]"','  - target: "[['+target+']]"','  - target: "'+target+'"']:
                with self.subTest(line=line):
                    self.assertEqual(suggest.extract_existing_links('---\nlinks:\n'+line+'\n---\n'),{'target'})
        for line in ['  - "[[#Heading]]"','  - "[[#Heading|Display]]"','  - target: ""']:
            with self.subTest(line=line):self.assertEqual(suggest.extract_existing_links('---\nlinks:\n'+line+'\n---\n'),set())
        self.assertEqual(suggest.extract_existing_links('---\nmetadata:\n  target: "[[not-edge#H|A]]"\n---\n[[real#H|A]]'),{'real'})

    def test_real_index_existing_targets_not_suggested(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);d=root/'brain/notes';d.mkdir(parents=True)
            source=d/'source.md';source.write_text('---\ntitle: Quartz source\nlinks:\n  - "[[alias|Display]]"\n  - "[[anchor#Heading]]"\n  - "[[both#^block|Display]]"\n  - target: "brain/notes/mapping.md#Heading|Display"\n---\nEvidence')
            for name in ['alias','anchor','both','mapping','unlinked']:(d/(name+'.md')).write_text('---\ntitle: Quartz '+name+'\n---\nEvidence')
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            db=root/'.secondbrain/vault.fts5.db';before=db.read_bytes();note=source.read_bytes();conn=sqlite3.connect(db)
            try:
                self.assertEqual({Path(row[0]).stem for row in conn.execute('SELECT target_path FROM edges')},{'alias','anchor','both','mapping'})
                self.assertEqual([r['slug'] for r in suggest.suggest_for_note(conn,str(source),tmp)],['unlinked'])
            finally:conn.close()
            self.assertEqual((db.read_bytes(),source.read_bytes()),(before,note))

if __name__=='__main__':unittest.main()
