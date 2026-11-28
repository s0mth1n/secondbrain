"""Native tool bridge and synthetic review sequence, not installed-host E2E."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch
import test_harness as fixture


class HermesAssertionTests(fixture.VaultCase):
    def setUp(self):
        super().setUp()
        self.plugin = fixture.HermesProviderTests.load_provider(self)
        self.provider = self.plugin.SecondBrainProvider()
        self.provider.initialize('review-sequence', cwd=str(self.vault))
        self.source = self.vault / 'brain/notes/source.md'
        self.source.parent.mkdir(parents=True)
        self.source.write_bytes(b'Speaker: Worker A\r\nRuntime is Rust.\r\n')

    def call(self, name, args=None):
        return json.loads(self.provider.handle_tool_call('secondbrain_' + name, args or {}))

    def test_native_ambiguous_read_refuses_and_exact_path_recovers(self):
        for name in ("alpha", "beta"):
            (self.source.parent / (name + ".md")).write_text(
                "---\ntitle: Shared source\nwiki_key: shared-source\n---\n" + name)
        before = {str(p):p.read_bytes() for p in self.vault.rglob('*') if p.is_file()}
        error = self.call('read', {'path':'shared-source'})
        self.assertIn('ambiguous note',error['error'])
        self.assertIn('brain/notes/alpha.md',error['error'])
        self.assertIn('brain/notes/beta.md',error['error'])
        read = self.call('read', {'path':'brain/notes/beta.md'})
        self.assertEqual(read['path'],'brain/notes/beta.md')
        self.assertTrue(read['content'].endswith('beta'))
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.vault.rglob('*') if p.is_file()})

    def test_native_search_literal_query_operand_and_real_logging_state(self):
        import sqlite3
        note = self.vault / 'brain/notes/flags.md'
        note.write_text('---\ntitle: Flags\n---\nhelp vault strict log access query')
        subprocess.run([sys.executable, str(self.vault / 'execution/indexer.py'), '--rebuild', str(self.vault)], capture_output=True, check=True)
        db = self.vault / '.secondbrain/vault.fts5.db'
        with sqlite3.connect(db) as conn:
            conn.execute('CREATE TABLE access_log(id INTEGER PRIMARY KEY,path TEXT,query TEXT,ts REAL)')
            conn.execute("INSERT INTO access_log VALUES(1,'sentinel',NULL,0)")
        real_run = subprocess.run
        commands = []
        def recorded(cmd, *args, **kwargs):
            commands.append(cmd)
            return real_run(cmd, *args, **kwargs)
        with patch('subprocess.run', side_effect=recorded):
            for query in ['--help', '--vault', '--strict', '--log-access']:
                result = self.call('search', {'query': query})
                self.assertIsInstance(result, list)
                self.assertEqual(commands[-1][2:4], ['--query', query])
        with sqlite3.connect(db) as conn:
            self.assertEqual(conn.execute('SELECT path FROM access_log').fetchall(), [('sentinel',)])

    def test_authoritative_schema_parity_and_bundle(self):
        import assertion_tools
        import mcp_server
        native = {s['name'][len('secondbrain_'):]:s for s in self.provider.get_tool_schemas() if s['name'].startswith('secondbrain_assertion_')}
        mcp = {t['name']:t for t in mcp_server.TOOLS if t['name'].startswith('assertion_')}
        self.assertEqual(set(native), set(assertion_tools.ASSERTION_OPS))
        self.assertEqual(set(native), set(mcp))
        for name in native:
            self.assertEqual(native[name]['parameters'], mcp[name]['inputSchema'])
            self.assertEqual(native[name]['description'], mcp[name]['description'])
        schemas = self.provider.get_tool_schemas()
        next(s for s in schemas if s['name']=='secondbrain_assertion_evidence')['parameters']['properties'].clear()
        self.assertIn('source_path', next(s for s in self.provider.get_tool_schemas() if s['name']=='secondbrain_assertion_evidence')['parameters']['properties'])
        bundle = Path(self.tmp.name) / 'hermes_plugin'
        self.assertEqual((bundle/'skills/secondbrain-memory/SKILL.md').read_bytes(), (fixture.REPO_ROOT/'integrations/skills/secondbrain-memory/SKILL.md').read_bytes())
        self.assertIn('version: 0.2.4', (bundle/'plugin.yaml').read_text())
        with patch.object(self.provider._core, 'build_start_context', return_value='context'):
            start = self.provider.system_prompt_block()
        self.assertIn(str(bundle/'skills/secondbrain-memory/SKILL.md'),start)
        self.assertIn('not a server-enforced approval',start)

    def test_native_reviewed_sequence_no_write_until_explicit_put(self):
        first = self.call('assertion_subject', {'payload':{'label':'Worker'},'request_id':'subject-a'})['event']
        second = self.call('assertion_subject', {'payload':{'label':'Worker'},'request_id':'subject-b'})['event']
        self.assertEqual(first['actor'],'hermes')
        self.assertNotEqual(first['id'],second['id'])
        page = self.call('assertion_get', {'limit':1})
        self.assertTrue(page['truncated']); self.assertFalse(page['complete']); self.assertEqual(page['total_matching'],2)
        self.assertIsNotNone(page['next_offset'])
        read = self.call('read', {'path':'brain/notes/source.md'})
        before = {p.name:p.read_bytes() for p in (self.vault/'.assertions').glob('*.json')}
        e = self.call('assertion_evidence', {'source_path':read['path'],'quote':'Runtime is Rust.','expected_revision':read['revision']})
        self.assertNotIn('error',e)
        self.assertEqual(before,{p.name:p.read_bytes() for p in (self.vault/'.assertions').glob('*.json')})
        self.source.write_bytes(b'Speaker: Worker B\r\nRuntime is Rust.\r\n')
        refused = self.call('assertion_evidence', {'source_path':read['path'],'quote':'Runtime is Rust.','expected_revision':read['revision']})
        self.assertIn('context revision changed',refused['error'])
        self.assertEqual(before,{p.name:p.read_bytes() for p in (self.vault/'.assertions').glob('*.json')})
        self.source.write_bytes(b'Speaker: Worker A\r\nRuntime is Rust.\r\n')
        # This fixture now explicitly approves this exact payload. The server
        # does not enforce conversational approval; it merely executes put.
        payload = {**e,'subject_id':first['id'],'predicate':'runtime','value':'Rust','claim_kind':'reported_claim'}
        put = self.call('assertion_put', {'payload':payload,'request_id':'approved-one','actor':'synthetic-reviewer'})
        self.assertEqual(put['event']['actor'],'synthetic-reviewer')
        retry = self.call('assertion_put', {'payload':payload,'request_id':'approved-one','actor':'synthetic-reviewer'})
        self.assertTrue(retry['idempotent'])
        claims = self.call('assertion_get', {'subject_id':first['id']})
        self.assertEqual(claims['records'][0]['source_integrity'],'match')
        found=self.call('assertion_search',{'query':'Rust'})
        self.assertEqual(found['records'][0]['id'],put['event']['id'])
        self.assertEqual(found['records'][0]['payload']['subject_id'],first['id'])
        self.assertIn('error',self.call('assertion_search',{'query':'!!!'}))
        self.assertEqual(self.call('assertion_get', {'subject_id':second['id']})['total_matching'],0)
        self.assertTrue(self.call('assertion_validate')['valid'])
        self.assertIn('event',self.call('assertion_retract',{'payload':{'assertion_id':put['event']['id'],'reason':'synthetic explicit review'},'request_id':'approved-retract'}))
        self.assertTrue(self.call('assertion_get', {'subject_id':first['id']})['records'][0]['retracted'])
        self.assertIn('error',self.call('assertion_put',{'payload':payload}))

    def test_global_gate_blocks_all_new_native_routes(self):
        import assertion_tools
        for via in ('env','config'):
            if via=='config':
                (self.vault/'.secondbrain').mkdir(exist_ok=True)
                (self.vault/'.secondbrain/harness.json').write_text('{"hooks":false}')
            with patch.dict(os.environ, {'SB_HOOKS':'0'} if via=='env' else {}):
                before={str(p):p.read_bytes() for p in self.vault.rglob('*') if p.is_file()}
                self.assertEqual(self.provider.get_tool_schemas(),[])
                for name in assertion_tools.ASSERTION_OPS:
                    self.assertIn('disabled',self.call(name)['error'])
                self.assertEqual(before,{str(p):p.read_bytes() for p in self.vault.rglob('*') if p.is_file()})

    def test_owning_context_contract_mutation_gate(self):
        mutation_names = {'assertion_subject','assertion_put','assertion_retract','capture_review_promote','remember'}
        # Owning API agent_context is optional: omission preserves primary.
        # Explicit null/unknown values are not primary and must fail closed.
        for context in ('subagent','cron','flush','unknown',None,'',False):
            with self.subTest(context=context):
                provider = self.plugin.SecondBrainProvider()
                provider.initialize('context', cwd=str(self.vault), agent_context=context)
                names={s['name'][len('secondbrain_'):] for s in provider.get_tool_schemas()}
                self.assertFalse(names & mutation_names)
                self.assertTrue({'assertion_evidence','assertion_get','assertion_validate','assertion_search'} <= names)
                before={str(p):p.read_bytes() for p in self.vault.rglob('*') if p.is_file()}
                for name in mutation_names:
                    result=json.loads(provider.handle_tool_call('secondbrain_'+name,{}))
                    self.assertIn('primary agent_context',result['error'])
                self.assertEqual(before,{str(p):p.read_bytes() for p in self.vault.rglob('*') if p.is_file()})
                read=json.loads(provider.handle_tool_call('secondbrain_read',{'path':'brain/notes/source.md'}))
                evidence=json.loads(provider.handle_tool_call('secondbrain_assertion_evidence',{'source_path':read['path'],'quote':'Runtime is Rust.','expected_revision':read['revision']}))
                self.assertNotIn('error',evidence)
                self.assertTrue(json.loads(provider.handle_tool_call('secondbrain_assertion_validate',{}))['valid'])
                self.assertEqual(json.loads(provider.handle_tool_call('secondbrain_assertion_get',{}))['total_matching'],0)
                self.assertEqual(json.loads(provider.handle_tool_call('secondbrain_assertion_search',{'query':'runtime'}))['total_matching'],0)
        primary = self.plugin.SecondBrainProvider()
        primary.initialize('primary', cwd=str(self.vault), agent_context='primary')
        for provider in (self.provider,primary):
            names={s['name'][len('secondbrain_'):] for s in provider.get_tool_schemas()}
            self.assertTrue(mutation_names <= names)
        uninitialized=self.plugin.SecondBrainProvider()
        self.assertIn('vault not found',json.loads(uninitialized.handle_tool_call('secondbrain_assertion_subject',{}))['error'])

    def test_explicit_vault_binding_does_not_use_mcp_global(self):
        import assertion_tools
        import mcp_server
        wrong = self.vault / 'wrong-host-vault'
        wrong.mkdir()
        with patch.object(mcp_server, 'VAULT', str(wrong)):
            sid = self.call('assertion_subject', {'payload':{'label':'Bound here'},'request_id':'bound-one'})['event']['id']
            self.assertEqual(self.call('assertion_get')['records'][0]['id'],sid)
            self.assertEqual(list(wrong.iterdir()),[])
        self.assertFalse((wrong/'.assertions').exists())

    def test_shared_contract_import_has_no_host_or_vault_side_effects(self):
        script = '''import importlib.util,sys,os
from unittest.mock import patch
p=sys.argv[1]
spec=importlib.util.spec_from_file_location("fresh_assertion_contract",p)
m=importlib.util.module_from_spec(spec)
with patch("os.mkdir",side_effect=AssertionError("mkdir")),patch("os.open",side_effect=AssertionError("open")):
 spec.loader.exec_module(m)
 assert len(m.tool_schemas())==7
assert "mcp_server" not in sys.modules
assert "assertions" not in sys.modules
assert "store" not in sys.modules
'''
        p=subprocess.run([sys.executable,'-c',script,str(fixture.EXEC/'assertion_tools.py')],capture_output=True,text=True)
        self.assertEqual(p.returncode,0,p.stderr)


    def test_preinitialize_registration_snapshot_routes_after_initialize(self):
        # Actual owning MemoryManager.add_provider snapshots names before init.
        # This reproduces its ordering without pretending to run the host here.
        provider=self.plugin.SecondBrainProvider()
        before={str(p):p.read_bytes() for p in self.vault.rglob('*') if p.is_file()}
        registered={s['name']:provider for s in provider.get_tool_schemas()}
        self.assertEqual(len(registered),12)
        self.assertIsNone(provider._core)
        self.assertEqual(provider._vault,'')
        self.assertEqual(provider._session,'')
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.vault.rglob('*') if p.is_file()})
        self.assertIn('vault not found',json.loads(provider.handle_tool_call('secondbrain_read',{'path':'brain/notes/source.md'}))['error'])
        provider.initialize('actual-order',cwd=str(self.vault),agent_context='primary')
        result=json.loads(registered['secondbrain_read'].handle_tool_call('secondbrain_read',{'path':'brain/notes/source.md'}))
        self.assertIn('Runtime is Rust.',result['content'])
        provider.initialize('nonprimary',agent_context='subagent')
        for name,args in [('secondbrain_assertion_subject',{'payload':{'label':'No write'},'request_id':'no-write'}),('secondbrain_capture_review_promote',{}),('secondbrain_remember',{'type':'note','slug':'forbidden','body':'No canonical write'})]:
            self.assertNotIn(name,{s['name'] for s in provider.get_tool_schemas()})
            self.assertIn('primary',json.loads(registered[name].handle_tool_call(name,args))['error'])

    def test_preinitialize_global_disable_and_missing_vault_no_mutation(self):
        provider=self.plugin.SecondBrainProvider()
        before={str(p):p.read_bytes() for p in self.vault.rglob('*') if p.is_file()}
        with patch.dict(os.environ,{'SB_HOOKS':'0'}):
            self.assertEqual(provider.get_tool_schemas(),[])
        self.assertIsNone(provider._core)
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.vault.rglob('*') if p.is_file()})
        (self.vault/'.secondbrain').mkdir(exist_ok=True)
        (self.vault/'.secondbrain/harness.json').write_text('{"hooks":false}')
        self.assertEqual(provider.get_tool_schemas(),[])
        (self.vault/'.secondbrain/harness.json').write_text('{bad')
        self.assertEqual(provider.get_tool_schemas(),[])
        with patch.object(self.plugin,'_find_vault',return_value=''):
            self.assertEqual(provider.get_tool_schemas(),[])


    def test_remember_primary_create_dedup_and_all_other_contexts_no_write(self):
        args={'type':'note','slug':'primary-durable','title':'Primary durable','body':'Synthetic primary-only canonical note'}
        before={str(p):p.read_bytes() for p in self.vault.rglob('*') if p.is_file()}
        for context in ('subagent','cron','flush','unknown',None,'',False):
            provider=self.plugin.SecondBrainProvider()
            registered={s['name'] for s in provider.get_tool_schemas()}
            self.assertIn('secondbrain_remember',registered)
            self.assertIn('vault not found',json.loads(provider.handle_tool_call('secondbrain_remember',args))['error'])
            provider.initialize('nonprimary',agent_context=context)
            self.assertNotIn('secondbrain_remember',{s['name'] for s in provider.get_tool_schemas()})
            self.assertIn('primary',json.loads(provider.handle_tool_call('secondbrain_remember',args))['error'])
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.vault.rglob('*') if p.is_file()})
        saved=self.call('remember',args)
        self.assertTrue((self.vault/saved['path']).is_file())
        self.assertIn('error',self.call('remember',args))
        self.assertEqual(len(list((self.vault/'brain/notes').glob('*primary-durable.md'))),1)
