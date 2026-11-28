"""Startup project state eligibility, independent of prompt recall/search."""
import importlib.util
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
EXEC = ROOT / 'execution'


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, EXEC / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class StartupEligibilityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.vault = Path(self.tmp.name)
        self.ctx = load('context_state_test', 'context.py')
        self.h = load('harness_context_state_test', 'harness.py')
        self.env = {**os.environ, 'SECOND_BRAIN_DIR': str(self.vault)}
        for name, state in [('live', 'active'), ('current', 'current'), ('missing', None),
                             ('replaced', 'superseded'), ('retired', 'deprecated'),
                             ('pending', 'proposed'), ('quoted-retired', '"deprecated"'),
                             ('quoted-old', "'superseded'"), ('quoted-live', '"current"'),
                             ('empty-state', ''), ('quoted-pending', '"proposed"')]:
            self.write(name, state)

    def write(self, name, state):
        p = self.vault / ('brain/decisions/' + name + '.md')
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('---\ntitle: Aster ' + name + '\ntype: DecisionRecord\nwiki_key: ' + name
                     + '\nscope: aster\ntags:\n  - aster\n'
                     + ('truth_state: ' + state + '\n' if state is not None else '')
                     + '---\n# Aster ' + name + '\nEvidenceMarker' + name + '\n')

    def build(self):
        subprocess.run([sys.executable, str(EXEC / 'indexer.py'), '--rebuild', str(self.vault)],
                       env=self.env, check=True, capture_output=True)

    def scoped(self):
        return mock.patch.multiple(self.ctx, VAULT_DIR=self.vault,
                                   DB_PATH=str(self.vault / '.secondbrain/vault.fts5.db'),
                                   BRAIN_DIR=str(self.vault / 'brain'))

    def assert_eligibility(self):
        with self.scoped():
            active, old = self.ctx.get_scoped_knowledge('aster', max_items=100)
            self.assertEqual({Path(n['file']).stem for n in active},
                             {'live', 'current', 'missing', 'quoted-live', 'empty-state'})
            self.assertEqual({Path(n['file']).stem for n in old}, {'replaced', 'quoted-old'})
            context = self.ctx.assemble_context('aster', 'generic', max_tokens=5000)
            self.assertNotIn('EvidenceMarkerretired', context)
            self.assertNotIn('EvidenceMarkerpending', context)
            self.assertNotIn('EvidenceMarkerquoted-retired', context)
            self.assertIn('[SUPERSEDED]', context)

    def test_startup_preserves_stale_after_without_treating_it_as_validity(self):
        for path in (self.vault / 'brain/decisions').glob('*.md'):
            path.unlink()
        for name, metadata in (('old', '2000-01-01'), ('future', '2999-01-01'),
                               ('invalid-date', 'not-a-date')):
            self.write(name, 'active')
            path = self.vault / ('brain/decisions/' + name + '.md')
            path.write_text(path.read_text().replace('truth_state: active\n',
                            'truth_state: active\nstale_after: ' + metadata + '\n'))
        for indexed in (False, True):
            with self.subTest(indexed=indexed):
                if indexed: self.build()
                with self.scoped():
                    active, _ = self.ctx.get_scoped_knowledge('aster', max_items=100)
                    by_name = {Path(n['file']).stem:n for n in active}
                    for name, value in (('old','2000-01-01'), ('future','2999-01-01'),
                                        ('invalid-date','not-a-date')):
                        self.assertEqual(by_name[name]['stale_after'], value)
                        self.assertEqual(by_name[name]['truth_state'], 'active')
                    context = self.ctx.assemble_context('aster', 'generic', max_tokens=5000)
                    self.assertIn('stale_after: \"2000-01-01\"', context)
                    self.assertIn('freshness metadata, not fact validity', context)
                    self.assertNotIn('[EXPIRED]', context)

    def test_old_index_without_stale_column_uses_usable_fallback(self):
        db = self.vault / '.secondbrain/vault.fts5.db'
        db.parent.mkdir()
        with sqlite3.connect(db) as conn:
            conn.execute('CREATE TABLE vault(path, title, truth_state, content, plane, tags)')
        self.assert_eligibility()

    def test_literal_display_does_not_classify_dates_or_create_markup(self):
        self.build()
        values = ('', '   ', 'not-a-date', '2026-11-12', '2999-01-01',
                  '2026-11-12T00:00:00Z', '2026-11-12T05:30:00+05:30',
                  '<b>[x]*_`</b>\n# fake heading')
        for value in values:
            with self.subTest(value=value):
                with sqlite3.connect(self.vault / '.secondbrain/vault.fts5.db') as conn:
                    conn.execute('UPDATE vault SET stale_after=?', (value,))
                with self.scoped():
                    active, _ = self.ctx.get_scoped_knowledge('aster')
                    self.assertEqual(active[0]['stale_after'], value)
                    text = self.ctx.assemble_context('aster', 'generic', max_tokens=5000)
                    self.assertNotIn('\n# fake heading', text)
                    self.assertNotIn('<b>', text)
                    self.assertNotIn('[EXPIRED]', text)
                    self.assertEqual('stale_after:' in text, bool(value.strip()))
                    if value.strip() and '<' not in value:
                        self.assertIn(value, text)

    def test_stale_selected_index_rows_do_not_override_current_sources(self):
        for path in (self.vault / 'brain/decisions').glob('*.md'):
            path.unlink()
        for change in ('deprecated', 'superseded', 'body', 'scope', 'deleted'):
            with self.subTest(change=change):
                self.write('source', 'active')
                path = self.vault / 'brain/decisions/source.md'
                self.build()
                if change == 'deleted':
                    path.unlink()
                else:
                    source = path.read_text()
                    if change in ('deprecated', 'superseded'):
                        source = source.replace('truth_state: active', 'truth_state: ' + change)
                    elif change == 'scope':
                        source = source.replace('aster', 'different-project').replace('Aster', 'Other')
                    else:
                        source = source.replace('EvidenceMarkersource', 'NewSourceMarker')
                    path.write_text(source)
                with self.scoped():
                    text = self.ctx.assemble_context('aster', 'generic', max_tokens=5000)
                if change in ('deprecated', 'scope', 'deleted', 'body'):
                    self.assertNotIn('EvidenceMarkersource', text)
                if change == 'body': self.assertIn('NewSourceMarker', text)
                if change == 'superseded':
                    self.assertIn('[SUPERSEDED]', text)
                    self.assertNotIn('### Active Architectural Decisions', text)

    def test_selected_source_read_limits_and_path_refusals(self):
        for path in (self.vault / 'brain/decisions').glob('*.md'):
            path.unlink()
        for kind in ('file-link', 'directory-link', 'fifo', 'oversize', 'invalid-utf8', 'traversal'):
            with self.subTest(kind=kind):
                source = self.vault / 'brain/decisions/source.md'
                if source.exists() or source.is_symlink(): source.unlink()
                self.write('source', 'active')
                self.build()
                outside = self.vault.parent / (self.vault.name + '-outside')
                outside.mkdir(exist_ok=True)
                outside_note = outside / 'outside.md'
                outside_note.write_text('OutsideShouldNeverAppear')
                if kind == 'file-link':
                    source.unlink(); source.symlink_to(outside_note)
                elif kind == 'directory-link':
                    source.unlink(); source.parent.rmdir(); source.parent.symlink_to(outside)
                elif kind == 'fifo':
                    source.unlink(); os.mkfifo(source)
                elif kind == 'oversize': source.write_bytes(b'x' * (self.ctx.STARTUP_NOTE_MAX_BYTES + 1))
                elif kind == 'invalid-utf8': source.write_bytes(b'\xff')
                else:
                    with sqlite3.connect(self.vault / '.secondbrain/vault.fts5.db') as conn:
                        conn.execute("UPDATE vault SET path='../outside-aster.md'")
                with self.scoped():
                    active, old = self.ctx.get_scoped_knowledge('aster')
                self.assertEqual((active, old), ([], []))
                if source.parent.is_symlink():
                    source.parent.unlink(); source.parent.mkdir()
                elif source.exists() or source.is_symlink(): source.unlink()
                outside_note.unlink(); outside.rmdir()

    def test_changed_source_incomplete_opening_metadata_is_not_active_prose(self):
        for path in (self.vault / 'brain/decisions').glob('*.md'):
            path.unlink()
        cases = ('---\ntitle: Aster\ntruth_state: deprecated\nHiddenBrokenMarker\n',
                 '---\ntitle: Aster\ntruth_state: deprecated\n---not-a-delimiter\nHiddenBrokenMarker\n',
                 '---')
        for source in cases:
            with self.subTest(source=source):
                self.write('aster', 'active')
                self.build()
                path = self.vault / 'brain/decisions/aster.md'
                path.write_text(source)
                with self.scoped():
                    self.assertEqual(self.ctx.get_scoped_knowledge('aster'), ([], []))
        # Absence of an opening metadata block keeps indexed plain-note support.
        self.write('aster', 'active')
        self.build()
        path.write_text('Plain updated Aster body. PlainSourceMarker\n')
        with self.scoped():
            active, _ = self.ctx.get_scoped_knowledge('aster')
            self.assertIn('PlainSourceMarker', active[0]['excerpt'])

    def test_without_index(self):
        self.assert_eligibility()

    def test_with_index(self):
        self.build()
        self.assert_eligibility()

    def test_broken_index_falls_back_without_reactivating_retired_notes(self):
        p = self.vault / '.secondbrain/vault.fts5.db'
        p.parent.mkdir(parents=True)
        p.write_bytes(b'not a database')
        self.assert_eligibility()

    def test_ineligible_rows_cannot_crowd_out_current_before_limit(self):
        self.build()
        conn = sqlite3.connect(self.vault / '.secondbrain/vault.fts5.db')
        conn.execute('DELETE FROM vault')
        for i in range(20):
            conn.execute('INSERT INTO vault(path,title,truth_state,plane,content) VALUES(?,?,?,?,?)',
                         ('brain/decisions/retired'+str(i)+'.md', 'Aster retired', 'deprecated',
                          'institutional', 'RetiredEvidence'))
        conn.execute('INSERT INTO vault(path,title,truth_state,plane,content) VALUES(?,?,?,?,?)',
                     ('brain/decisions/live.md', 'Aster live', 'active', 'institutional', 'CurrentEvidence'))
        conn.commit(); conn.close()
        with self.scoped():
            active, _ = self.ctx.get_scoped_knowledge('aster')
            self.assertEqual([n['file'] for n in active], ['brain/decisions/live.md'])

    def test_actual_session_start_context_applies_policy(self):
        # Startup selects at most three active items. Keep this eligibility
        # control below that quota so it does not assume tied SQLite row order.
        for name in ('current', 'missing', 'quoted-live', 'empty-state'):
            (self.vault / ('brain/decisions/' + name + '.md')).unlink()
        self.build()
        cfg = {**self.h.DEFAULTS, 'user_context_chars': 0, 'context_max_tokens': 5000}
        result = self.h.build_start_context(str(self.vault), '/synthetic/aster', cfg, agent='generic')
        self.assertNotIn('EvidenceMarkerretired', result)
        self.assertNotIn('EvidenceMarkerpending', result)
        self.assertIn('EvidenceMarkerlive', result)
        self.assertIn('[SUPERSEDED]', result)


if __name__ == '__main__':
    unittest.main()
