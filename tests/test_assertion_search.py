"""Explicit stored-claim discovery, not semantic retrieval accuracy."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import assertions as a


class AssertionSearchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.vault = Path(self.temp.name)
        self.source = self.vault / 'brain/notes/source.md'
        self.source.parent.mkdir(parents=True)
        self.source.write_bytes('Worker A runtime is Rust.\r\nWorker B runtime is Python.\r\nCafé café CAFÉ. 東京 service.\r\n'.encode())
        self.sid = a.write(self.vault,'subject',{'label':'Jordan'},'subject-a','fixture')['event']['id']
        self.other = a.write(self.vault,'subject',{'label':'Jordan'},'subject-b','fixture')['event']['id']
        self.first = self.add(self.sid,'runtime','Rust','Worker A runtime is Rust.','rust')
        self.second = self.add(self.other,'runtime','Python','Worker B runtime is Python.','python')

    def tearDown(self):
        self.temp.cleanup()

    def add(self,sid,predicate,value,quote,request,**kw):
        return a.write(self.vault,'assert', {**a.evidence(self.vault,'brain/notes/source.md',quote),
                       'subject_id':sid,'predicate':predicate,'value':value,'claim_kind':'reported_claim',**kw},request,'fixture')['event']

    def test_content_discovery_distinct_subjects_and_whole_records(self):
        rows = a.search(self.vault,'runtime')['records']
        self.assertEqual(len(rows),2)
        self.assertEqual({r['payload']['subject_id'] for r in rows},{self.sid,self.other})
        self.assertEqual({r['subject_label'] for r in rows},{'Jordan'})
        result = a.search(self.vault,'Rust')
        self.assertEqual(result['records'][0]['id'],self.first['id'])
        self.assertEqual(result['records'][0]['source_integrity'],'match')
        self.assertEqual(result['records'][0]['validity'],'not_requested')
        self.assertEqual(result['records'][0]['support_status'],'source_match_not_truth')
        self.assertFalse(result['records'][0]['quote_truncated'])
        self.assertEqual(a.search(self.vault,'Rust',subject_id=self.other)['total_matching'],0)
        self.assertEqual(a.search(self.vault,'runtime',predicate='runtime')['total_matching'],2)
        self.assertEqual(a.search(self.vault,'absent')['total_matching'],0)
        with self.assertRaises(ValueError):a.search(self.vault,'runtime',subject_id='unregistered')

    def test_unicode_all_token_and_transparent_rank(self):
        third = self.add(self.sid,'drink','café','Café café CAFÉ.','cafe',scope='東京 service')
        result = a.search(self.vault,'CAFE\u0301 café 東京')
        self.assertEqual(result['query_terms'],['café','東京'])
        self.assertEqual(result['records'][0]['id'],third['id'])
        self.assertEqual(result['records'][0]['lexical_field_score'],3)
        self.assertEqual(a.search(self.vault,'caf')['total_matching'],0)
        self.assertEqual(a.search(self.vault,'Rust nonexistent')['total_matching'],0)
        self.assertEqual(a.lexical_tokens('ＲＵＳＴ_runtime'),'rust runtime'.split())
        for query in ('',' ','!!!','___','x'*513,' '.join('t'+str(i) for i in range(33)),True,12):
            with self.subTest(query=query),self.assertRaises(ValueError):a.search(self.vault,query)
        ordered=a.search(self.vault,'runtime')['records']
        self.assertEqual([r['id'] for r in ordered],sorted([r['id'] for r in ordered]))

    def test_retraction_integrity_and_validity_never_hidden_by_default(self):
        a.write(self.vault,'retract',{'assertion_id':self.first['id'],'reason':'fixture review'},'retract','fixture')
        self.source.write_bytes(self.source.read_bytes()+b'context changed')
        result=a.search(self.vault,'runtime')
        self.assertEqual(result['total_matching'],2)
        self.assertTrue(next(r for r in result['records'] if r['id']==self.first['id'])['retracted'])
        self.assertTrue(all(r['source_integrity']=='changed' for r in result['records']))
        self.assertEqual(a.search(self.vault,'runtime',integrity='match')['total_matching'],0)
        self.assertEqual(a.search(self.vault,'runtime',integrity='needs_review')['total_matching'],2)
        self.assertEqual(a.search(self.vault,'runtime',retraction='unretracted')['total_matching'],1)
        self.assertEqual(a.search(self.vault,'runtime',retraction='retracted')['records'][0]['id'],self.first['id'])
        at='2026-05-01T00:00:00Z'
        self.assertEqual(a.search(self.vault,'runtime',valid_at=at,validity_filter='unknown')['total_matching'],2)
        for filters in ({'integrity':'current'},{'retraction':'active'},{'validity_filter':'known_inside'},{'validity_filter':'current'},{'limit':True},{'max_bytes':0},{'offset':-1}):
            with self.assertRaises(ValueError):a.search(self.vault,'runtime',**filters)
        self.source.unlink()
        self.assertTrue(all(r['source_integrity']=='missing' for r in a.search(self.vault,'runtime')['records']))
        os.mkfifo(self.source)
        self.assertTrue(all(r['source_integrity']=='unsafe' for r in a.search(self.vault,'runtime')['records']))
        with patch.object(a,'source_bytes',side_effect=PermissionError('private fixture')):
            self.assertTrue(all(r['source_integrity']=='unreadable' for r in a.search(self.vault,'runtime')['records']))

    def test_known_bounds_and_object_label_discovery(self):
        p={**a.evidence(self.vault,'brain/notes/source.md','Worker A runtime is Rust.'),
           'subject_id':self.sid,'predicate':'supports','object_id':self.other,'claim_kind':'plan',
           'valid_from':'2026-01-01T00:00:00Z','valid_to':'2026-02-01T00:00:00Z'}
        event=a.write(self.vault,'assert',p,'object','fixture')['event']
        result=a.search(self.vault,'Jordan supports',valid_at='2026-01-10T00:00:00Z',validity_filter='known_inside')
        self.assertEqual(result['records'][0]['id'],event['id'])
        self.assertEqual(result['records'][0]['object_label'],'Jordan')
        self.assertEqual(a.search(self.vault,'supports',valid_at='2026-02-01T00:00:00Z',validity_filter='known_outside')['total_matching'],1)

    def test_pages_budget_corruption_and_no_canonical_effect(self):
        before={p.name:p.read_bytes() for p in (self.vault/'.assertions').glob('*')}
        one=a.search(self.vault,'runtime',limit=1)
        two=a.search(self.vault,'runtime',limit=1,offset=one['next_offset'])
        self.assertTrue(one['truncated']);self.assertFalse(one['complete'])
        self.assertTrue(two['complete']);self.assertNotEqual(one['records'][0]['id'],two['records'][0]['id'])
        blocked=a.search(self.vault,'runtime',max_bytes=1)
        self.assertEqual(blocked['records'],[]);self.assertTrue(blocked['page_blocked_by_record_bytes'])
        self.assertEqual(blocked['next_offset'],0);self.assertFalse(blocked['complete'])
        self.assertEqual(before,{p.name:p.read_bytes() for p in (self.vault/'.assertions').glob('*')})
        (self.vault/'.assertions/corruption.json').write_text('{bad')
        with self.assertRaises((ValueError,json.JSONDecodeError)):a.search(self.vault,'no matches',limit=1)

    def test_legal_large_event_fits_expanded_explicit_maximum(self):
        self.source.write_text('界'*8000+' runtime',encoding='utf-8')
        evidence=a.evidence(self.vault,'brain/notes/source.md','界'*8000)
        payload={**evidence,'subject_id':self.sid,'predicate':'runtime','value':'界'*600,
                 'claim_kind':'reported_claim','scope':'界'*1000}
        event=a.write(self.vault,'assert',payload,'界'*512,'界'*512)['event']
        self.assertLessEqual(len((a.canonical(event)+'\n').encode()),a.MAX_EVENT_BYTES)
        blocked=a.search(self.vault,'runtime',subject_id=self.sid,max_bytes=1)
        self.assertTrue(blocked['page_blocked_by_record_bytes'])
        self.assertFalse(blocked['next_record_exceeds_maximum'])
        records=[];offset=0
        for _ in range(4):
            page=a.search(self.vault,'runtime',subject_id=self.sid,max_bytes=131072,limit=1,offset=offset)
            records.extend(page['records'])
            if page['complete']:break
            self.assertGreater(page['next_offset'],offset)
            offset=page['next_offset']
        self.assertIn(event['id'],{r['id'] for r in records})
        large=next(r for r in records if r['id']==event['id'])
        self.assertEqual(large['payload']['quote'],'界'*8000)
        self.assertLessEqual(len(a.canonical(large).encode()),131072)
        with self.assertRaises(ValueError):a.search(self.vault,'runtime',max_bytes=131073)
        # Existing get retains its original budget contract.
        with self.assertRaises(ValueError):a.query(self.vault,self.sid,max_bytes=64001)

    def test_empty_store_lock_side_effect_is_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            result=a.search(root,'runtime')
            self.assertEqual(result['records'],[])
            self.assertTrue(result['complete'])
            self.assertTrue((root/'.secondbrain/write.lock').exists())
            self.assertFalse((root/'.assertions').exists())
            self.assertFalse((root/'.secondbrain/vault.fts5.db').exists())

    def test_cli_and_actual_stdio_share_discovery_contract(self):
        request={'query':'Rust'}
        cli=subprocess.run([str(EXEC/'sb'),'assertions','--vault',str(self.vault),'search','--json-input','-'],input=json.dumps(request),capture_output=True,text=True)
        self.assertEqual(cli.returncode,0,cli.stderr)
        self.assertEqual(json.loads(cli.stdout)['records'][0]['id'],self.first['id'])
        proc=subprocess.Popen([sys.executable,str(EXEC/'mcp_server.py')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env={**os.environ,'SECOND_BRAIN_DIR':str(self.vault)})
        def call(method,params):
            proc.stdin.write(json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params})+'\n');proc.stdin.flush()
            return json.loads(proc.stdout.readline())['result']
        try:
            call('initialize',{'protocolVersion':'2025-06-18'})
            tools={t['name']:t for t in call('tools/list',{})['tools']}
            self.assertEqual(tools['assertion_search']['inputSchema']['required'],['query'])
            result=call('tools/call',{'name':'assertion_search','arguments':request})
            self.assertFalse(result.get('isError',False))
            row=json.loads(result['content'][0]['text'])['records'][0]
            self.assertEqual(row['id'],self.first['id'])
            e=call('tools/call',{'name':'assertion_evidence','arguments':{'source_path':row['payload']['source_path'],'quote':row['payload']['quote']}})
            self.assertEqual(json.loads(e['content'][0]['text'])['source_sha256'],row['payload']['source_sha256'])
            invalid=call('tools/call',{'name':'assertion_search','arguments':{'query':'!!!'}})
            self.assertTrue(invalid['isError'])
        finally:
            proc.terminate();proc.wait(timeout=5)
            for stream in (proc.stdin,proc.stdout,proc.stderr):stream.close()


if __name__=='__main__':unittest.main()
