"""Optional lexical prose gate tradeoffs, never representative recall quality."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

EXEC=Path(__file__).resolve().parents[1]/'execution'


class RecallProseGateTests(unittest.TestCase):
    def load(self):
        spec=importlib.util.spec_from_file_location('prose_gate',EXEC/'harness.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

    def test_default_false_config_type_and_old_explicit_config_compatibility(self):
        m=self.load()
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(m.load_config(tmp)['recall_require_prose_match'])
            path=Path(tmp)/'.secondbrain/harness.json';path.parent.mkdir()
            for value in [False,True]:
                path.write_text(json.dumps({'recall_require_prose_match':value}));self.assertEqual(m.load_config(tmp)['recall_require_prose_match'],value)
            path.write_text(json.dumps({'recall_require_prose_match':'true'}));self.assertFalse(m.load_config(tmp)['hooks'])
            path.write_text(json.dumps({'recall':True}));self.assertFalse(m.load_config(tmp)['recall_require_prose_match'])

    def test_lexical_stemming_unicode_and_commonterm_are_not_entailment(self):
        m=self.load()
        for query,excerpt,expected in [('worker','Workers use Go.',True),('नील पसंदीदा','नील की पसंदीदा भाषा हिंदी है।',True),('prefer','नील की पसंदीदा भाषा हिंदी है।',False),('unseen payment','An unrelated payment exists.',True),('unknown','No matching text.',False),('sqlite','',False)]:
            with self.subTest(query=query):self.assertEqual(m._recall_prose_matches(query,excerpt),expected)

    def test_recall_tradeoffs_source_and_delivered_budget(self):
        m=self.load()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'brain/note.md';source.parent.mkdir();source.write_text('BodySnapshot')
            hit={'path':'brain/note.md','title':'MetadataOnly Velarium','truth_state':'active','score':-1.0,'excerpt':'Unrelated prose','source_fingerprint':hashlib.sha256(source.read_bytes()).hexdigest()}
            proc=subprocess.CompletedProcess([],0,json.dumps([hit]),'');cfg=dict(m.DEFAULTS,min_prompt_chars=0)
            with mock.patch.object(m,'_run',return_value=proc):
                legacy=m.recall(tmp,'Velarium query',cfg);self.assertIn('brain/note.md',legacy)
                cfg['recall_require_prose_match']=True;self.assertEqual(m.recall(tmp,'Velarium query',cfg),'')
                hit['excerpt']='Velarium prose';proc.stdout=json.dumps([hit]);self.assertIn('brain/note.md',m.recall(tmp,'Velarium query',cfg))
                source.write_text('CurrentChanged');self.assertEqual(m.recall(tmp,'Velarium query',cfg),'')
                source.write_text('BodySnapshot')
                hit['excerpt']='Unrelated '*35+'Velarium';proc.stdout=json.dumps([hit]);self.assertEqual(m.recall(tmp,'Velarium query',cfg),'')
                hit['excerpt']='Padding '*20+'Velarium';proc.stdout=json.dumps([hit]);cfg['recall_max_chars']=len(legacy.split(': Unrelated')[0])+5
                self.assertEqual(m.recall(tmp,'Velarium query',cfg),'')
                cfg['recall_require_prose_match']=False;self.assertIn('brain/note.md',m.recall(tmp,'Velarium query',cfg))

    def test_no_refill_or_bypass_when_optin_and_lexical_failure_omits(self):
        m=self.load();cfg=dict(m.DEFAULTS,recall_require_prose_match=True,min_prompt_chars=0)
        proc=subprocess.CompletedProcess([],0,json.dumps([{'path':'brain/note.md','title':'Meta','truth_state':'active','score':-1.0,'excerpt':'No evidence','source_fingerprint':'0'*64}]),'')
        with mock.patch.object(m,'_run',return_value=proc) as run,mock.patch.object(m,'_recall_source_matches',return_value=True):
            self.assertEqual(m.recall('/unused','UniqueQuery',cfg),'');self.assertEqual(run.call_count,1)
        with mock.patch.object(m.sqlite3,'connect',side_effect=m.sqlite3.OperationalError('FixtureFTSUnavailable')):
            self.assertFalse(m._recall_prose_matches('query','query'))

    def test_crafted_json_surrogate_omits_optin_hit_without_changing_default(self):
        m=self.load();cfg=dict(m.DEFAULTS,min_prompt_chars=0)
        hit={'path':'brain/note.md','title':'Meta','truth_state':'active','score':-1.0,'excerpt':'ab'+chr(0xd800)+' query','source_fingerprint':'0'*64}
        proc=subprocess.CompletedProcess([],0,json.dumps([hit]),'')
        with mock.patch.object(m,'_run',return_value=proc),mock.patch.object(m,'_recall_source_matches',return_value=True):
            self.assertIn('brain/note.md',m.recall('/unused','query',cfg))
            cfg['recall_require_prose_match']=True
            self.assertEqual(m.recall('/unused','query',cfg),'')
        self.assertFalse(m._recall_prose_matches(chr(0xd800),'query'))
        self.assertTrue(m._recall_prose_matches('query','query'))

    def test_explicit_search_remains_metadata_searchable(self):
        m=self.load()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'brain/notes/neutral.md';p.parent.mkdir(parents=True);p.write_text('---\ntitle: Velarium\ntags: [metadata]\n---\nUnrelated prose\n')
            subprocess.run([sys.executable,str(EXEC/'indexer.py'),'--rebuild',tmp],check=True,capture_output=True)
            cfg=dict(m.DEFAULTS,recall_require_prose_match=True,min_prompt_chars=0)
            self.assertEqual(m.recall(tmp,'Velarium query',cfg),'')
            import os
            result=subprocess.run(['bash',str(EXEC/'search-fts.sh'),'--query','Velarium','--format','json'],env=dict(os.environ,SECOND_BRAIN_DIR=tmp),capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr);self.assertEqual(json.loads(result.stdout)[0]['path'],'brain/notes/neutral.md')


if __name__=='__main__':unittest.main()
