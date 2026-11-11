"""Explicit assertion contract, synthetic sources only, not memory-quality eval."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock
EXEC=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(EXEC))
import assertions as a

class AssertionsTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.v=Path(self.tmp.name)/'vault';self.v.mkdir()
  self.path=self.v/'brain/notes/source.md';self.path.parent.mkdir(parents=True)
  self.path.write_bytes('---\r\ntitle: Source\r\n---\r\nRuntime is Rust.\r\nPreference is blue. é\r\n'.encode())
  self.s=a.write(self.v,'subject',{'label':'Jordan'},'subject1','tester')['event']['id']
 def tearDown(self):self.tmp.cleanup()
 def payload(self,quote='Runtime is Rust.',**kw):
  raw=self.path.read_bytes();t=raw.decode();start=t.index(quote)
  return {'subject_id':self.s,'predicate':'runtime','value':'Rust','source_path':'brain/notes/source.md','source_sha256':hashlib.sha256(raw).hexdigest(),'quote':quote,'start_char':start,'end_char':start+len(quote),'claim_kind':'reported_claim',**kw}
 def put(self,request='assert1',**kw):return a.write(self.v,'assert',self.payload(**kw),request,'tester')['event']
 def test_roundtrip_same_name_isolation_multivalue_modality(self):
  other=a.write(self.v,'subject',{'label':'Jordan'},'subject2','tester')['event']['id']
  e=self.put();self.put('assert2',value='Go',claim_kind='plan')
  q=a.query(self.v,self.s);self.assertEqual(len(q['records']),2);self.assertTrue(q['multiple_values']);self.assertEqual(q['semantic_conflict'],'not_assessed')
  self.assertEqual(a.query(self.v,other)['records'],[])
  for r in q['records']:self.assertEqual(r['source_integrity'],'match')
  self.assertFalse(a.query(self.v,self.s)['truncated'])
  self.assertEqual(len(e['id']),32)
 def test_idempotent_retry_after_source_deletion_and_mismatch(self):
  p=self.payload();first=a.write(self.v,'assert',p,'same','tester');self.path.unlink()
  retry=a.write(self.v,'assert',p,'same','tester');self.assertTrue(retry['idempotent']);self.assertEqual(first['event'],retry['event'])
  with self.assertRaises(ValueError):a.write(self.v,'subject',{'label':'Other'},'same','tester')
  q=a.query(self.v,self.s);self.assertEqual(q['records'][0]['source_integrity'],'missing');self.assertEqual(q['records'][0]['payload']['quote'],'Runtime is Rust.')
 def test_wrong_revision_span_and_unregistered_subject_refused(self):
  before=len(a.load(self.v))
  for changes in [{'source_sha256':'0'*64},{'quote':'Wrong quote text'},{'subject_id':'Jordan'}]:
   p=self.payload();p.update(changes)
   with self.assertRaises(ValueError):a.write(self.v,'assert',p,'bad','tester')
   self.assertEqual(len(a.load(self.v)),before)
 def test_unicode_crlf_exact_snapshot_and_source_changes(self):
  e=self.put(quote='Preference is blue. é')
  self.assertEqual(a.query(self.v,self.s)['records'][0]['source_integrity'],'match')
  self.path.write_bytes(self.path.read_bytes()+b'new text')
  q=a.query(self.v,self.s)['records'][0];self.assertEqual(q['source_integrity'],'changed');self.assertEqual(q['support_status'],'needs_review')
  self.assertEqual(q['payload']['source_sha256'],e['payload']['source_sha256'])
 def test_validity_halfopen_unknown_one_sided_and_utc(self):
  self.put(valid_from='2030-01-01T01:00:00+01:00',valid_to='2030-02-01T00:00:00Z')
  for t,want in [('2029-12-31T23:59:59Z','known_outside'),('2030-01-01T00:00:00Z','known_inside'),('2030-02-01T00:00:00Z','known_outside')]:
   self.assertEqual(a.query(self.v,self.s,valid_at=t)['records'][0]['validity'],want)
  for low,high,t,want in [(None,None,'2030-01-01T00:00:00Z','unknown'),('2031-01-01T00:00:00Z',None,'2030-01-01T00:00:00Z','known_outside'),(None,'2029-01-01T00:00:00Z','2030-01-01T00:00:00Z','known_outside')]:
   self.assertEqual(a.validity({'valid_from':a.instant(low),'valid_to':a.instant(high)},a.instant(t)),want)
  with self.assertRaises(ValueError):self.put('bad',valid_from='2030-01-01')
  with self.assertRaises(ValueError):self.put('bad',valid_from='2031-01-01T00:00:00Z',valid_to='2030-01-01T00:00:00Z')
 def test_retraction_retains_evidence_and_revalidation_link(self):
  old=self.put();new=self.put('new',revalidates=old['id'])
  a.write(self.v,'retract',{'assertion_id':old['id'],'reason':'Reviewed correction'},'retract1','tester')
  rows={r['id']:r for r in a.query(self.v,self.s)['records']}
  self.assertTrue(rows[old['id']]['retracted']);self.assertFalse(rows[new['id']]['retracted'])
  self.assertEqual(rows[old['id']]['payload']['quote'],'Runtime is Rust.')
 def test_symlink_components_and_nonregular_sources_refused(self):
  outside=Path(self.tmp.name)/'outside.md';outside.write_text('Runtime is Rust.')
  self.path.unlink();self.path.symlink_to(outside)
  with self.assertRaises(ValueError):self.put()
  self.path.unlink();self.path.write_text('Runtime is Rust.');self.path.parent.rename(self.v/'brain/renamed');self.path.parent.symlink_to(self.v/'brain/renamed',target_is_directory=True)
  with self.assertRaises(ValueError):self.put()
 def test_whole_set_validation_corruption_and_cyclic_revalidation(self):
  first=self.put();second=self.put('second',revalidates=first['id'])
  p=self.v/'.assertions'/f"{first['id']}.json";record=json.loads(p.read_text());record['payload']['revalidates']=second['id'];p.write_text(json.dumps(record))
  with self.assertRaisesRegex(ValueError,'cyclic'):a.query(self.v,self.s,limit=1)
  p.write_text('corrupt')
  with self.assertRaisesRegex(ValueError,'invalid event'):a.query(self.v,self.s,limit=1)
 def test_output_budgets_and_continuation_never_clip_quote(self):
  for i in range(3):self.put(str(i),value=str(i))
  first=a.query(self.v,self.s,limit=1);self.assertTrue(first['truncated']);self.assertEqual(first['total_matching'],3);self.assertEqual(first['next_offset'],1)
  second=a.query(self.v,self.s,offset=first['next_offset'],limit=1)
  self.assertNotEqual(first['records'][0]['id'],second['records'][0]['id'])
  tiny=a.query(self.v,self.s,max_bytes=1);self.assertEqual(tiny['records'],[]);self.assertTrue(tiny['truncated']);self.assertEqual(tiny['next_offset'],0)
 def test_prepublication_failure_no_event_postpublication_ambiguous_retry(self):
  p=self.payload();before=len(a.load(self.v))
  with mock.patch.object(a.os,'link',side_effect=OSError('injected')):
   with self.assertRaises(OSError):a.write(self.v,'assert',p,'pre','tester')
  self.assertEqual(len(a.load(self.v)),before)
  real=a.os.fsync;count=0
  def fail_dir(fd):
   nonlocal count
   count+=1
   if count==3:raise OSError('dirsync')
   return real(fd)
  with mock.patch.object(a.os,'fsync',side_effect=fail_dir):
   with self.assertRaisesRegex(RuntimeError,'published but durability unconfirmed'):a.write(self.v,'assert',p,'post','tester')
  self.assertEqual(len(a.load(self.v)),before+1)
  self.assertTrue(a.write(self.v,'assert',p,'post','tester')['idempotent'])
  self.assertFalse(list((self.v/'.assertions').glob('.pending-*')))
 def test_typed_scalar_idempotency_and_strict_schema(self):
  p=self.payload(value=1);a.write(self.v,'assert',p,'typed','tester')
  for value in (True,1.0):
   with self.subTest(value=value):
    with self.assertRaisesRegex(ValueError,'different content'):
     a.write(self.v,'assert',{**p,'value':value},'typed','tester')
  record=next(p for p in (self.v/'.assertions').glob('*.json'))
  e=json.loads(record.read_text());e['schema_version']=True;record.write_text(json.dumps(e))
  with self.assertRaisesRegex(ValueError,'schema'):a.query(self.v,self.s)
 def test_postpublication_cleanup_failure_and_retry_sync_status(self):
  p=self.payload();real=a.os.unlink
  def fail_pending(path,*args,**kw):
   if Path(path).name.startswith('.pending-'):raise PermissionError('injected cleanup')
   return real(path,*args,**kw)
  with mock.patch.object(a.os,'unlink',side_effect=fail_pending):
   with self.assertRaisesRegex(RuntimeError,'published; pending cleanup failed; retry SAME request_id'):
    a.write(self.v,'assert',p,'cleanup','tester')
  self.assertEqual(len(a.query(self.v,self.s)['records']),1)
  with mock.patch.object(a.os,'fsync',side_effect=OSError('retry sync')):
   with self.assertRaisesRegex(RuntimeError,'already published; durability retry failed; retry SAME request_id'):
    a.write(self.v,'assert',p,'cleanup','tester')
  self.assertTrue(a.write(self.v,'assert',p,'cleanup','tester')['idempotent'])
 def test_no_overwrite_even_unexpected_uuid_collision(self):
  self.put();before={p.name:p.read_bytes() for p in (self.v/'.assertions').glob('*.json')}
  class Same:
   hex=next(e['id'] for e in a.load(self.v) if e['op']=='assert')
  with mock.patch.object(a.uuid,'uuid4',return_value=Same()):
   with self.assertRaises(FileExistsError):self.put('collision')
  self.assertEqual(before,{p.name:p.read_bytes() for p in (self.v/'.assertions').glob('*.json')})
 def test_audit_clock_does_not_order_retraction_and_reference_sets(self):
  first=self.put();a.write(self.v,'retract',{'assertion_id':first['id'],'reason':'Reviewed'},'ret','tester')
  for p in (self.v/'.assertions').glob('*.json'):
   e=json.loads(p.read_text());e['recorded_at']='1900-01-01T00:00:00.000000+00:00' if e['op']=='retract' else '2100-01-01T00:00:00.000000+00:00';p.write_text(json.dumps(e))
  # Coherent manual timestamp edits aren't authenticated, but cannot reorder state.
  self.assertTrue(a.query(self.v,self.s)['records'][0]['retracted'])
 def test_multivalue_grouped_per_predicate_and_excludes_retractions(self):
  first=self.put();self.put('other',predicate='color',value='blue')
  self.assertFalse(a.query(self.v,self.s)['multiple_values'])
  self.put('runtime2',value='Go');self.assertTrue(a.query(self.v,self.s)['multiple_values'])
  a.write(self.v,'retract',{'assertion_id':first['id'],'reason':'Reviewed'},'ret','tester')
  self.assertFalse(a.query(self.v,self.s)['multiple_values'])
 def test_mcp_and_cli_contract(self):
  import mcp_server as m
  with mock.patch.object(m,'VAULT',str(self.v)):
   output=m.call_tool('assertion_subject',{'payload':{'label':'Other'},'request_id':'mcp-sub','actor':'reviewer'})
   self.assertFalse(output.get('isError',False))
   output=m.call_tool('assertion_get',{'subject_id':'unknown'})
   self.assertTrue(output['isError'])
  result=subprocess.run([str(EXEC/'sb'),'assertions','--vault',str(self.v),'validate'],capture_output=True,text=True)
  self.assertEqual(result.returncode,0,result.stderr);self.assertTrue(json.loads(result.stdout)['valid'])
 def test_backup_restore_rebuild_exclusion_and_git_selection(self):
  e=self.put();expected=a.query(self.v,self.s)['records']
  subprocess.run(['git','init','-q',str(self.v)],check=True)
  ignored=subprocess.run(['git','-C',str(self.v),'check-ignore','.assertions/'+e['id']+'.json'],capture_output=True)
  self.assertNotEqual(ignored.returncode,0)
  subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',str(self.v)],check=True,capture_output=True)
  with sqlite3.connect(self.v/'.secondbrain/vault.fts5.db') as db:self.assertEqual(db.execute("SELECT count(*) FROM vault WHERE path LIKE '.assertions/%'").fetchone()[0],0)
  spec=importlib.util.spec_from_file_location('assert_backup',EXEC/'backup-snapshot.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
  archive=Path(self.tmp.name)/'snapshot.tar.gz';m.archive(self.v,archive)
  restored=Path(self.tmp.name)/'restored';restored.mkdir()
  with tarfile.open(archive) as tar:tar.extractall(restored)
  subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',str(restored)],check=True,capture_output=True)
  self.assertEqual(a.query(restored,self.s)['records'],expected)
  self.assertEqual((restored/'.assertions').stat().st_mode & 0o777,0o700)
  self.assertTrue(all(p.stat().st_mode & 0o777==0o600 for p in (restored/'.assertions').glob('*.json')))
 def test_actual_concurrent_idempotent_writers(self):
  payload=json.dumps(self.payload());code="import sys,json;sys.path.insert(0,sys.argv[1]);import assertions as a;a.write(sys.argv[2],'assert',json.loads(sys.argv[3]),'shared','worker')"
  ps=[subprocess.Popen([sys.executable,'-c',code,str(EXEC),str(self.v),payload],stderr=subprocess.PIPE) for _ in range(3)]
  for p in ps:
   _,err=p.communicate(timeout=10);self.assertEqual(p.returncode,0,err)
  self.assertEqual(len(a.query(self.v,self.s)['records']),1)
if __name__=='__main__':unittest.main()
