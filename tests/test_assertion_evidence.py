"""Evidence preparation and actual stdio workflow, not installed-client E2E."""
import hashlib,json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
EXEC=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(EXEC))
import assertions as a

class EvidenceTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.v=Path(self.tmp.name)/'vault';self.v.mkdir()
  self.source=self.v/'brain/notes/source.md';self.source.parent.mkdir(parents=True)
  self.raw='---\r\ntitle: Source\r\n---\r\nRuntime is Rust.\r\nCafé is open.\r\n'.encode();self.source.write_bytes(self.raw)
 def tearDown(self):self.tmp.cleanup()
 def snapshot(self):return {str(p.relative_to(self.v)):(p.stat().st_mode,p.read_bytes() if p.is_file() else None) for p in self.v.rglob('*')}
 def test_crlf_unicode_full_hash_offsets_and_no_writes(self):
  before=self.snapshot();e=a.evidence(self.v,'brain/notes/source.md','Café is open.')
  self.assertEqual(e['source_sha256'],hashlib.sha256(self.raw).hexdigest())
  self.assertEqual(self.raw.decode()[e['start_char']:e['end_char']],e['quote'])
  self.assertEqual(before,self.snapshot());self.assertFalse((self.v/'.secondbrain').exists());self.assertFalse((self.v/'.assertions').exists())
 def test_read_revision_guard_refuses_context_change_even_same_quote(self):
  import store
  self.source.write_bytes('Speaker: Jordan A\r\nStatus: deployed\r\n'.encode())
  read=store.read_note(str(self.v),'brain/notes/source.md')
  before=self.snapshot()
  e=a.evidence(self.v,'brain/notes/source.md','Status: deployed',expected_revision=read['revision'])
  self.assertEqual(e['source_sha256'][:16],read['revision']);self.assertEqual(len(e),5);self.assertEqual(before,self.snapshot())
  self.source.write_bytes('Speaker: Jordan B\r\nStatus: deployed\r\n'.encode())
  before=self.snapshot()
  with self.assertRaisesRegex(ValueError,'context revision changed'):
   a.evidence(self.v,'brain/notes/source.md','Status: deployed',expected_revision=read['revision'])
  self.assertEqual(before,self.snapshot())
  self.assertEqual(a.evidence(self.v,'brain/notes/source.md','Status: deployed')['quote'],'Status: deployed')
  newer=store.read_note(str(self.v),'brain/notes/source.md')
  self.assertEqual(a.evidence(self.v,'brain/notes/source.md','Status: deployed',expected_revision=newer['revision'])['source_sha256'][:16],newer['revision'])
 def test_expected_revision_exact_format(self):
  before=self.snapshot()
  for revision in ('',True,1,1.0,[],{},'A'*16,'a'*15,'a'*17,'a'*64,'g'*16,'a'*16+'\n'):
   with self.subTest(revision=revision),self.assertRaisesRegex(ValueError,'exactly 16 lowercase'):
    a.evidence(self.v,'brain/notes/source.md','Runtime',expected_revision=revision)
  self.assertEqual(before,self.snapshot())
 def test_ambiguous_overlap_and_explicit_offset(self):
  self.source.write_text('ababa')
  with self.assertRaisesRegex(ValueError,'ambiguous'):a.evidence(self.v,'brain/notes/source.md','aba')
  e=a.evidence(self.v,'brain/notes/source.md','aba',2);self.assertEqual(e['end_char'],5)
  with self.assertRaisesRegex(ValueError,'does not match'):a.evidence(self.v,'brain/notes/source.md','aba',1)
 def test_empty_oversize_missing_and_wrong_offsets_no_effects(self):
  before=self.snapshot()
  for quote,start in [('',None),('x'*8001,None),('missing',None),('Runtime',True),('Runtime',-1)]:
   with self.subTest(start=start,size=len(quote)):
    with self.assertRaises(ValueError):a.evidence(self.v,'brain/notes/source.md',quote,start)
  self.assertEqual(before,self.snapshot())
 def test_changed_source_refuses_put_and_memory_read_unchanged(self):
  import store
  e=a.evidence(self.v,'brain/notes/source.md','Runtime is Rust.')
  read=store.read_note(str(self.v),'brain/notes/source.md');self.assertEqual(len(read['revision']),16);self.assertNotIn('\r',read['content'])
  sid=a.write(self.v,'subject',{'label':'Worker'},'subject','reviewer')['event']['id']
  self.source.write_bytes(self.raw+b'changed')
  with self.assertRaisesRegex(ValueError,'revision changed'):
   a.write(self.v,'assert',{**e,'subject_id':sid,'predicate':'runtime','value':'Rust','claim_kind':'reported_claim'},'put','reviewer')
  self.assertEqual(a.query(self.v,sid)['total_matching'],0)
 def test_path_and_nonregular_refusals_prompt(self):
  for path in ['../escape.md','.secondbrain/raw.md','brain/../source.md']:
   with self.assertRaises((ValueError,FileNotFoundError)):a.evidence(self.v,path,'Runtime')
  self.source.unlink();os.mkfifo(self.source)
  with self.assertRaisesRegex(ValueError,'not regular'):a.evidence(self.v,'brain/notes/source.md','Runtime')
 def test_stdio_mcp_reviewed_workflow_and_schema(self):
  proc=subprocess.Popen([sys.executable,str(EXEC/'mcp_server.py')],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env={**os.environ,'SECOND_BRAIN_DIR':str(self.v)})
  number=0
  def request(method,params):
   nonlocal number
   number+=1;proc.stdin.write(json.dumps({'jsonrpc':'2.0','id':number,'method':method,'params':params})+'\n');proc.stdin.flush();r=json.loads(proc.stdout.readline());self.assertNotIn('error',r);return r['result']
  def call(name,args):
   r=request('tools/call',{'name':name,'arguments':args});self.assertFalse(r.get('isError',False),r);return json.loads(r['content'][0]['text'])
  try:
   request('initialize',{'protocolVersion':'2025-06-18'})
   tools={t['name']:t for t in request('tools/list',{})['tools']}
   payload=tools['assertion_put']['inputSchema']['properties']['payload']
   self.assertIn('source_sha256',payload['required']);self.assertEqual(len(payload['oneOf']),2)
   self.assertEqual(tools['assertion_evidence']['inputSchema']['properties']['expected_revision']['pattern'],'^[0-9a-f]{16}$')
   self.assertEqual(tools['assertion_evidence']['inputSchema']['properties']['expected_revision']['type'],['string','null'])
   before=self.snapshot();null_e=call('assertion_evidence',{'source_path':'brain/notes/source.md','quote':'Runtime is Rust.','expected_revision':None});self.assertEqual(null_e['quote'],'Runtime is Rust.');self.assertEqual(before,self.snapshot())
   read=call('memory_read',{'path':'brain/notes/source.md'})
   before=self.snapshot();e=call('assertion_evidence',{'source_path':'brain/notes/source.md','quote':'Runtime is Rust.','expected_revision':read['revision']});self.assertEqual(before,self.snapshot())
   self.source.write_bytes(self.raw+b'context changed')
   refused=request('tools/call',{'name':'assertion_evidence','arguments':{'source_path':'brain/notes/source.md','quote':'Runtime is Rust.','expected_revision':read['revision']}})
   self.assertTrue(refused['isError']);self.assertIn('context revision changed',refused['content'][0]['text'])
   self.source.write_bytes(self.raw)
   sid=call('assertion_subject',{'payload':{'label':'Worker'},'request_id':'stdio-sub','actor':'explicit-review'})['event']['id']
   result=call('assertion_put',{'payload':{**e,'subject_id':sid,'predicate':'runtime','value':'Rust','claim_kind':'reported_claim'},'request_id':'stdio-put','actor':'explicit-review'})
   q=call('assertion_get',{'subject_id':sid});self.assertEqual(q['records'][0]['id'],result['event']['id']);self.assertEqual(q['records'][0]['source_integrity'],'match')
  finally:
   proc.terminate();proc.wait(timeout=5)
   for stream in (proc.stdin,proc.stdout,proc.stderr):stream.close()
 def test_cli_evidence_works_without_sidecar(self):
  proc=subprocess.run([str(EXEC/'sb'),'assertions','--vault',str(self.v),'evidence','--json-input','-'],input=json.dumps({'source_path':'brain/notes/source.md','quote':'Runtime is Rust.','expected_revision':hashlib.sha256(self.raw).hexdigest()[:16]}),text=True,capture_output=True)
  self.assertEqual(proc.returncode,0,proc.stderr);self.assertEqual(json.loads(proc.stdout)['quote'],'Runtime is Rust.');self.assertFalse((self.v/'.secondbrain').exists())
if __name__=='__main__':unittest.main()
