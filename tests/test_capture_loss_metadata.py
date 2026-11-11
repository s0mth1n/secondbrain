"""Capture API local-loss metadata, not original conversation completeness."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import test_harness as fixture
sys.path.insert(0,str(fixture.EXEC))
import capture_review as review


class CaptureLossMetadataTests(fixture.VaultCase):
    def cap(self,prompt,assistant='Kept reply',maximum=40,session='local-loss'):
        cfg={**self.h.DEFAULTS,'field_max_chars':maximum}
        cid=self.h.capture(str(self.vault),'generic',session,'project',prompt,assistant,cfg=cfg)
        return cid, self.h.find_capture(str(self.vault),cid) if cid else None

    def test_exact_counts_and_flags_for_normal_unicode_crlf(self):
        text='Café 東京\r\nPlan not completed.'
        cid,rec=self.cap(text)
        meta=rec['capture_limits']
        self.assertEqual(meta['version'],1);self.assertEqual(meta['field_max_chars'],40)
        for role in ('prompt','assistant'):
            counts=meta[role]
            self.assertEqual(counts,dict(input_chars=len(rec[role]),safe_head_chars=len(rec[role]),redacted_chars=len(rec[role]),retained_chars=len(rec[role]),head_truncated=False,field_truncated=False,redaction_changed=False))
        read=review.read(str(self.vault),cid)
        self.assertFalse(read['local_loss']['prompt']['head_truncated'])
        self.assertIn('ONLY to capture API input',read['completeness'])
        self.assertIn('other turns omitted',read['completeness'])
        self.assertIn('not verified',read['metadata_authenticity'])

    def test_final_clipping_and_literal_marker_not_inferred(self):
        cid,rec=self.cap('A'*80)
        counts=rec['capture_limits']['prompt']
        self.assertFalse(counts['head_truncated']);self.assertTrue(counts['field_truncated'])
        self.assertEqual(counts['input_chars'],80)
        self.assertEqual(counts['retained_chars'],len(rec['prompt']))
        self.assertTrue(review.read(str(self.vault),cid)['local_loss']['prompt']['field_truncated'])
        cid,rec=self.cap('Literal ...[truncated]',session='literal')
        self.assertFalse(rec['capture_limits']['prompt']['field_truncated'])

    def test_head_and_final_truncation_and_missing_tail_not_retained(self):
        tail='PRIVATE_DISCARDED_SUFFIX'
        original=('kept word '*100)+tail
        cid,rec=self.cap(original)
        counts=rec['capture_limits']['prompt']
        self.assertTrue(counts['head_truncated']);self.assertTrue(counts['field_truncated'])
        self.assertEqual(counts['input_chars'],len(original))
        self.assertLessEqual(counts['safe_head_chars'],640)
        self.assertNotIn(tail,json.dumps(rec))
        self.assertNotIn(hashlib.sha256(tail.encode()).hexdigest(),json.dumps(rec))
        review.read(str(self.vault),cid)

    def test_whitespace_free_head_loss_and_empty_behavior_unchanged(self):
        cid,rec=self.cap('A'*1000)
        self.assertEqual(rec['prompt'],'')
        self.assertEqual(rec['capture_limits']['prompt']['safe_head_chars'],0)
        self.assertTrue(rec['capture_limits']['prompt']['head_truncated'])
        self.assertFalse(rec['capture_limits']['prompt']['field_truncated'])
        review.read(str(self.vault),cid)
        cid,rec=self.cap('A'*1000,assistant='',session='both-empty')
        self.assertIsNone(cid);self.assertIsNone(rec)

    def test_redaction_changed_not_secret_certification(self):
        cid,rec=self.cap('password=secret-synthetic-value',maximum=100)
        meta=rec['capture_limits']['prompt']
        self.assertTrue(meta['redaction_changed'])
        self.assertEqual(meta['input_chars'],len('password=secret-synthetic-value'))
        self.assertEqual(meta['redacted_chars'],len(rec['prompt']))
        self.assertNotIn('secret-synthetic-value',json.dumps(rec))
        self.assertIn('not guaranteed secret-free',review.read(str(self.vault),cid)['redaction'])

    def test_zero_and_small_limits_match_legacy_retained_text(self):
        for maximum in (0,1,2,14,15,16):
            with self.subTest(maximum=maximum):
                cid,rec=self.cap('long input '*20,assistant='reply here',maximum=maximum,session=str(maximum))
                if cid:
                    self.assertEqual(rec['prompt'],self.h._clip(self.h.redact(self.h._safe_head('long input '*20,16*maximum)),maximum))
                    review.read(str(self.vault),cid)
                else:
                    self.assertEqual(maximum,0)

    def test_legacy_read_unchanged_and_transition_one_new_id(self):
        original='Legacy content'
        legacy_id=hashlib.sha256('\x00'.join(['generic','transition','turn',original,'Reply']).encode()).hexdigest()[:12]
        d=self.vault/'.secondbrain/captures';d.mkdir(parents=True)
        legacy=dict(id=legacy_id,ts='2026-11-12T00:00:00Z',harness='generic',session_id='transition',project='project',kind='turn',prompt=original,assistant='Reply',trust='raw-unreviewed')
        import datetime
        path=d/(datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d')+'.jsonl')
        oldline=json.dumps(legacy)+'\n';path.write_text(oldline)
        old=review.read(str(self.vault),legacy_id)
        self.assertIsNone(old['local_loss']);self.assertIn('legacy local clipping unknown',old['completeness'])
        cid,new=self.cap(original,'Reply',session='transition')
        self.assertNotEqual(cid,legacy_id)
        before=path.read_bytes()
        again,_=self.cap(original,'Reply',session='transition')
        self.assertEqual(again,cid);self.assertEqual(path.read_bytes(),before)
        self.assertTrue(before.startswith(oldline.encode()))
        self.assertEqual(old['capture_digest'],review.read(str(self.vault),legacy_id)['capture_digest'])

    def test_different_loss_counts_different_ids_same_retained_content(self):
        first,r1=self.cap('A'*100,session='different-tail')
        second,r2=self.cap('A'*101,session='different-tail')
        self.assertEqual(r1['prompt'],r2['prompt']);self.assertNotEqual(first,second)
        # Deliberately no full-input hash: indistinguishable equal-length tails
        # remain collapsed. Do not describe v2 ID as original-input identity.
        third,r3=self.cap('A'*99+'B',session='different-tail')
        self.assertEqual(first,third)
        self.assertEqual(r1,r3)

    def test_invalid_counts_flags_unknown_shape_and_consistency_refused(self):
        cid,rec=self.cap('A'*80)
        mutations=[]
        for value in (True,-1,1.5,'80'):
            bad=copy.deepcopy(rec);bad['capture_limits']['prompt']['input_chars']=value;mutations.append(bad)
        for value in (0,1,'true',None):
            bad=copy.deepcopy(rec);bad['capture_limits']['prompt']['field_truncated']=value;mutations.append(bad)
        for where,key,value in [('top','version',True),('top','version',2),('top','field_max_chars',False),('top','field_max_chars',-1),('top','extra','bad'),('role','retained_chars',999),('role','safe_head_chars',999),('role','head_truncated',True),('role','field_truncated',False),('role','extra','bad')]:
            bad=copy.deepcopy(rec)
            target=bad['capture_limits'] if where=='top' else bad['capture_limits']['prompt']
            target[key]=value
            mutations.append(bad)
        for bad in mutations:
            with self.subTest(bad=bad['capture_limits']),self.assertRaises(ValueError):review.validate_limits(bad)
        bad=copy.deepcopy(rec);bad['capture_limits']['assistant']['redacted_chars']+=1
        with self.assertRaises(ValueError):review.validate_limits(bad)

    def test_digest_covers_metadata_and_promotion_refuses_count_drift(self):
        cid,rec=self.cap('A'*80)
        read=review.read(str(self.vault),cid)
        path=next((self.vault/'.secondbrain/captures').glob('*.jsonl'))
        # Coherent metadata rewrite still changes digest; consistency checks do
        # not authenticate manual history or prove true counts.
        rec['capture_limits']['prompt']['input_chars']+=1
        rec['capture_limits']['prompt']['safe_head_chars']+=1
        rec['capture_limits']['prompt']['redacted_chars']+=1
        path.write_text(json.dumps(rec)+'\n')
        self.assertNotEqual(read['capture_digest'],review.read(str(self.vault),cid)['capture_digest'])
        with self.assertRaisesRegex(ValueError,'changed'):
            review.promote(str(self.vault),cid,read['capture_digest'],'note','guarded','Guarded note','Reviewed explicit body')
        self.assertFalse(list(self.vault.glob('brain/notes/*.md')))

    def test_capture_size_cap_still_applies_with_metadata(self):
        cfg={**self.h.DEFAULTS,'max_capture_file_bytes':10}
        self.assertIsNone(self.h.capture(str(self.vault),'generic','cap','project','Input','Reply',cfg=cfg))
        self.assertEqual(list(self.h._iter_captures(str(self.vault))),[])
