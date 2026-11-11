"""Authoritative duplicate guards must serialize with note writes, not FTS refresh."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
EXEC = ROOT / 'execution'

WORKER = r'''
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import store
vault, name = sys.argv[2:]
original = store.dedup.find_duplicates
def before_lock(*a, **kw):
    result = original(*a, **kw)
    Path(vault, name + '.ready').touch()
    deadline = time.monotonic() + 10
    while len(list(Path(vault).glob('*.ready'))) < 2:
        if time.monotonic() > deadline: raise RuntimeError('barrier timeout')
        time.sleep(.005)
    return result
store.dedup.find_duplicates = before_lock
# Keep the prebuilt index stale even after the first writer commits its note.
store._fts_upsert = lambda *a: None
try:
    result = store.create_note(vault, 'note', name, title='Shared title', body=name)
    print(json.dumps({'outcome':'created', **result}))
except store.DuplicateError as e:
    print(json.dumps({'outcome':'duplicate', 'candidates':e.candidates}))
'''


class CaptureTitleRaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self.tmp.name)
        (self.vault / 'brain/notes').mkdir(parents=True)
        subprocess.run([sys.executable, str(EXEC/'indexer.py'), '--rebuild', str(self.vault)],
                       check=True, capture_output=True)
        sys.path.insert(0, str(EXEC))
        spec = importlib.util.spec_from_file_location('race_store', EXEC/'store.py')
        self.store = importlib.util.module_from_spec(spec);spec.loader.exec_module(self.store)

    def tearDown(self):
        sys.path.remove(str(EXEC))
        self.tmp.cleanup()

    def test_processes_same_title_different_paths_one_wins_with_stale_index(self):
        procs = [subprocess.Popen([sys.executable, '-c', WORKER, str(EXEC), str(self.vault), n],
                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                 for n in ('first', 'second')]
        try:
            outputs = [p.communicate(timeout=20) for p in procs]
        finally:
            for p in procs:
                if p.poll() is None:p.kill();p.wait()
        self.assertEqual([p.returncode for p in procs], [0, 0], outputs)
        outcomes = [json.loads(o[0]) for o in outputs]
        self.assertEqual(sorted(o['outcome'] for o in outcomes), ['created', 'duplicate'])
        self.assertEqual(len(list((self.vault/'brain/notes').glob('*.md'))), 1)
        loser = next(o for o in outcomes if o['outcome']=='duplicate')
        self.assertEqual(loser['candidates'][0]['reason'], 'same-title')

    def test_stale_index_cannot_hide_new_title(self):
        path = self.vault/'brain/notes/unindexed.md'
        path.write_text('---\ntitle: "Shared title"\n---\nSaved but not indexed.\n')
        with self.assertRaises(self.store.DuplicateError):
            self.store.create_note(str(self.vault), 'note', 'different', title='SHARED-title')
        out = self.store.create_note(str(self.vault), 'note', 'forced', title='Shared title', force=True)
        self.assertTrue((self.vault/out['path']).is_file())

    def test_title_after_long_frontmatter_is_not_missed(self):
        path = self.vault/'brain/notes/long.md'
        path.write_text('---\ndescription: "' + 'x'*2300 +
                        '"\ntitle: "Shared title"\n---\nBody.\n')
        subprocess.run([sys.executable, str(EXEC/'indexer.py'), '--rebuild', str(self.vault)],
                       check=True, capture_output=True)
        with self.assertRaises(self.store.DuplicateError):
            self.store.create_note(str(self.vault), 'note', 'different', title='Shared title')

    def test_body_title_line_does_not_create_false_conflict(self):
        (self.vault/'brain/notes/body.md').write_text(
            '---\ntitle: "Different title"\n---\ntitle: "Shared title"\n')
        out = self.store.create_note(str(self.vault), 'note', 'new', title='Shared title')
        self.assertTrue((self.vault/out['path']).is_file())

    def test_canonical_effective_titles_match_indexer_contract(self):
        # Table covers every title assignment branch in parse_note_metadata.
        cases = [
            ('plain.md', '# Legacy body', 'plain'),
            ('untitled.md', '---\ntype: Concept\n---\nBody', 'untitled'),
            ('invalid.md', '---\ntitle: Hidden\nBody', 'invalid'),
            ('quoted.md', "---\ntitle: 'O\'Brien notes'\n---\nBody", "O'Brien notes"),
            ('last.md', '---\ntitle: Earlier\ntitle: Final title\n---\nBody', 'Final title'),
            ('empty.md', '---\ntitle:\n---\nBody', ''),
        ]
        spec = importlib.util.spec_from_file_location('race_indexer', EXEC/'indexer.py')
        indexer = importlib.util.module_from_spec(spec);spec.loader.exec_module(indexer)
        for filename, raw, expected in cases:
            with self.subTest(filename=filename):
                path = self.vault/'brain/notes'/filename;path.write_text(raw)
                actual = indexer.parse_note_metadata(raw, 'brain/notes/'+filename)[0]
                self.assertEqual(actual, expected)
                matches = self.store.dedup._fs_title_scan(str(self.vault),
                            self.store.dedup.normalize_title(expected))
                self.assertIn('brain/notes/'+filename, [m['path'] for m in matches])
                if expected:
                    with self.assertRaises(self.store.DuplicateError):
                        self.store.create_note(str(self.vault), 'note', 'new-'+filename[:-3],
                                               title=expected)
                path.unlink()

    def test_deleted_index_row_does_not_create_false_title_conflict(self):
        with mock.patch.object(self.store, '_fts_upsert', lambda *a: None):
            p = self.store.create_note(str(self.vault), 'note', 'old', title='Old title')['path']
        subprocess.run([sys.executable, str(EXEC/'indexer.py'), '--rebuild', str(self.vault)],
                       check=True, capture_output=True)
        (self.vault/p).unlink()
        out = self.store.create_note(str(self.vault), 'note', 'new', title='Old title')
        self.assertTrue((self.vault/out['path']).is_file())


if __name__=='__main__':unittest.main()
