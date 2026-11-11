"""Synthetic single-machine capture-promotion state-machine regressions."""
import importlib
import json
import multiprocessing
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))


def promote_worker(vault, cid, index, first_read, second_read, results):
    import harness
    original = harness._promotions
    def snapshot(vault):
        value = original(vault)
        if index == 0:
            first_read.set()
            # On the fixed source the second read is serialized behind the
            # lifecycle lock. On baseline it happens while this snapshot waits.
            second_read.wait(1.0)
        else:
            second_read.set()
        return value
    harness._promotions = snapshot
    try:
        result = harness.promote(vault, cid, 'note', f'review-{index}',
                                 title=f'Distinct review {index}', body='Synthetic reviewed evidence')
        results.put(('ok', result['path']))
    except ValueError as exc:
        results.put(('rejected', str(exc)))


class CapturePromotionLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.vault = self.temp.name
        (Path(self.vault) / 'brain' / 'notes').mkdir(parents=True)
        (Path(self.vault) / 'INDEX.md').write_text('# Synthetic index\n')
        self.h = importlib.import_module('harness')
        self.store = importlib.import_module('store')
        self.cid = self.h.capture(self.vault, 'generic', 'synthetic-session', 'project',
                                  'Synthetic question', 'Synthetic answer')

    def tearDown(self):
        self.temp.cleanup()

    def promote(self, slug='review', **kwargs):
        return self.h.promote(self.vault, self.cid, 'note', slug,
                              title='Synthetic ' + slug, body='Reviewed synthetic evidence', **kwargs)

    def notes(self):
        return list((Path(self.vault) / 'brain' / 'notes').glob('*.md'))

    def test_two_processes_one_capture_exactly_one_success(self):
        ctx = multiprocessing.get_context('fork')
        first, second, queue = ctx.Event(), ctx.Event(), ctx.Queue()
        args = (self.vault, self.cid)
        workers = [ctx.Process(target=promote_worker, args=(*args, i, first, second, queue))
                   for i in (0, 1)]
        try:
            workers[0].start()
            self.assertTrue(first.wait(10))
            workers[1].start()
            for worker in workers:
                worker.join(20)
                self.assertEqual(worker.exitcode, 0)
            results = [queue.get(timeout=2) for _ in workers]
            self.assertEqual(sorted(r[0] for r in results), ['ok', 'rejected'], results)
            self.assertEqual(len(self.notes()), 1)
            decisions = (Path(self.vault) / '.secondbrain' / 'capture-decisions.jsonl').read_text().splitlines()
            self.assertEqual(len(decisions), 1)
        finally:
            for worker in workers:
                if worker.is_alive():
                    worker.terminate(); worker.join()
            queue.close(); queue.join_thread()

    def test_discard_after_promote_cannot_reenable_promotion(self):
        self.promote()
        with self.assertRaises(ValueError):
            self.h.discard(self.vault, self.cid)
        with self.assertRaises(ValueError):
            self.promote('second')
        self.assertEqual(self.h._promotions(self.vault)[self.cid]['decision'], 'promoted')
        self.assertEqual(len(self.notes()), 1)

    def test_legacy_discard_cannot_hide_prior_promotion(self):
        result = self.promote()
        # Simulate the ledger produced by an older discard implementation.
        self.h._decide(self.vault, self.cid, 'discarded')
        self.assertEqual(self.h._promotions(self.vault)[self.cid]['path'], result['path'])
        os.unlink(self.h._promotion_claim_path(self.vault, self.cid))
        with self.assertRaises(ValueError):
            self.promote('second')
        self.assertEqual(len(self.notes()), 1)

    def test_discard_before_promotion_remains_reviewable_and_promotable(self):
        self.h.discard(self.vault, self.cid)
        self.assertEqual(self.h.list_captures(self.vault), [])
        self.promote()
        self.assertEqual(self.h._promotions(self.vault)[self.cid]['decision'], 'promoted')
        with self.assertRaises(ValueError):
            self.promote('second')

    def test_input_and_duplicate_refusals_remain_retryable(self):
        for note_type, slug in [('invalid', 'review'), ('note', '../bad')]:
            with self.assertRaises(ValueError):
                self.h.promote(self.vault, self.cid, note_type, slug)
            self.assertFalse(os.path.exists(self.h._promotion_claim_path(self.vault, self.cid)))
        self.store.create_note(self.vault, 'note', 'existing', title='Existing', body='Synthetic')
        with self.assertRaises(self.store.DuplicateError):
            self.h.promote(self.vault, self.cid, 'note', 'existing', title='Existing')
        self.assertFalse(os.path.exists(self.h._promotion_claim_path(self.vault, self.cid)))
        self.promote()

    def test_canonical_title_refusal_releases_claim_for_corrected_retry(self):
        # Cross-slice: new title guard reads canonical content even before FTS
        # observes it; lifecycle refusal must not strand the raw capture.
        existing = Path(self.vault)/'brain/notes/unindexed.md'
        existing.write_text('---\ntitle: "Already decided"\n---\nSynthetic.\n')
        with self.assertRaises(self.store.DuplicateError):
            self.h.promote(self.vault, self.cid, 'note', 'different-slug',
                           title='ALREADY-decided', body='Reviewed')
        self.assertFalse(os.path.exists(self.h._promotion_claim_path(self.vault, self.cid)))
        result = self.promote('corrected')
        self.assertTrue((Path(self.vault)/result['path']).is_file())
        self.assertEqual(len(self.notes()), 2)
        self.assertEqual(self.h._promotions(self.vault)[self.cid]['path'], result['path'])

    def test_decision_append_failure_keeps_success_receipt_and_blocks_retry(self):
        with mock.patch.object(self.h, '_decide', side_effect=OSError('synthetic append failure')):
            with self.assertRaises(OSError):
                self.promote()
        claim = Path(self.h._promotion_claim_path(self.vault, self.cid))
        receipt = json.loads(claim.read_text())
        self.assertEqual(receipt['decision'], 'promoted')
        self.assertTrue((Path(self.vault) / receipt['path']).is_file())
        self.assertEqual(claim.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(ValueError):
            self.promote('second')
        self.assertEqual(len(self.notes()), 1)

    def test_post_write_failure_retains_ambiguous_claim(self):
        real = self.store.create_note
        def committed_then_failed(*args, **kwargs):
            real(*args, **kwargs)
            raise OSError('synthetic failure after canonical commit')
        with mock.patch.object(self.store, 'create_note', side_effect=committed_then_failed):
            with self.assertRaises(OSError):
                self.promote()
        receipt = json.loads(Path(self.h._promotion_claim_path(self.vault, self.cid)).read_text())
        self.assertEqual(receipt['decision'], 'promoting')
        with self.assertRaises(ValueError):
            self.promote('second')
        with self.assertRaises(ValueError):
            self.h.discard(self.vault, self.cid)
        self.assertEqual(len(self.notes()), 1)

    def test_process_exit_after_claim_blocks_retry_without_creating_note(self):
        ctx = multiprocessing.get_context('fork')
        def interrupted():
            import harness, store
            store.create_note = lambda *a, **k: os._exit(19)
            harness.promote(self.vault, self.cid, 'note', 'interrupted', title='Interrupted')
        proc = ctx.Process(target=interrupted)
        proc.start(); proc.join(10)
        self.assertEqual(proc.exitcode, 19)
        self.assertEqual(self.notes(), [])
        with self.assertRaises(ValueError):
            self.promote()

    def test_manual_promotion_still_works_with_automatic_capture_disabled(self):
        with mock.patch.dict(os.environ, {'SB_HOOKS': '0', 'SB_CAPTURE': '0'}):
            result = self.promote()
        self.assertTrue((Path(self.vault) / result['path']).is_file())

    def test_success_retains_raw_quarantine_and_provenance(self):
        result = self.promote(actor='synthetic-reviewer')
        history = self.store.revision_history(self.vault, result['path'])
        self.assertEqual(history[0]['source'], 'capture:' + self.cid)
        self.assertEqual(history[0]['actor'], 'synthetic-reviewer')
        self.assertIsNotNone(self.h.find_capture(self.vault, self.cid))
        self.assertEqual(self.h.list_captures(self.vault), [])
        self.assertFalse((Path(self.vault) / '.git').exists())


if __name__ == '__main__':
    unittest.main()
