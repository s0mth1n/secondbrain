"""Machine context operands stay data across Python and capsule CLI boundaries."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))


class ContextOperandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.vault = Path(self.tmp.name)
        (self.vault / 'execution').mkdir()
        shutil.copy2(EXEC / 'context-capsule.sh', self.vault / 'execution/context-capsule.sh')
        projects = self.vault / 'context/projects'
        projects.mkdir(parents=True)
        for name in ['ordinary', '--help', '--agent', '--max-tokens', '--no-relay', '--']:
            (projects / (name + '.json')).write_text(json.dumps({'project':name, 'description':'Marker' + name}))
        (self.vault / 'relay').mkdir()
        (self.vault / 'relay/STATE.md').write_text('RelaySecretMarker')
        self.env = dict(os.environ, SECOND_BRAIN_DIR=str(self.vault))

    def run_context(self, *args):
        return subprocess.run([sys.executable, str(EXEC / 'context.py'), *args], env=self.env,
                              capture_output=True, text=True, timeout=5)

    def test_context_and_capsule_literal_project_and_human_options(self):
        for name in ['ordinary', '--help', '--agent', '--max-tokens', '--no-relay', '--']:
            with self.subTest(project=name):
                p = self.run_context('--agent=--help', '--max-tokens', '2500', '--', name)
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertIn('Marker' + name, p.stdout)
                self.assertIn('# Agent Context Pack:', p.stdout)
                self.assertNotIn('RelaySecretMarker', p.stdout)
                self.assertNotIn('usage: context.py', p.stdout)
        p = self.run_context('ordinary', '--agent', 'human', '--max-tokens', '2500')
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('Markerordinary', p.stdout)
        p = self.run_context('--help')
        self.assertEqual(p.returncode, 0)
        self.assertIn('usage: context.py', p.stdout)
        for args, relay, marker in [(['ordinary'], True, 'Markerordinary'),
                                    (['ordinary', '--no-relay'], False, 'Markerordinary'),
                                    (['--no-relay', '--', '--no-relay'], False, 'Marker--no-relay')]:
            p = subprocess.run(['bash', str(EXEC / 'context-capsule.sh'), *args], env=self.env,
                               capture_output=True, text=True, timeout=5)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual('RelaySecretMarker' in p.stdout, relay)
            self.assertIn(marker, p.stdout)

    def test_actual_mcp_context_flag_project_and_agent(self):
        requests = [{'jsonrpc':'2.0', 'id':1, 'method':'initialize', 'params':{}}]
        for ident, project in enumerate(['ordinary', '--help', '--agent', '--max-tokens', '--no-relay', '--'], 2):
            requests.append({'jsonrpc':'2.0', 'id':ident, 'method':'tools/call',
                             'params':{'name':'memory_context', 'arguments':{'project':project, 'agent':'--help'}}})
        p = subprocess.run([sys.executable, str(EXEC / 'mcp_server.py')], env=self.env,
                           input='\n'.join(map(json.dumps, requests)) + '\n',
                           capture_output=True, text=True, timeout=8)
        self.assertEqual(p.returncode, 0, p.stderr)
        responses = list(map(json.loads, p.stdout.splitlines()))
        self.assertEqual(len(responses), len(requests))
        for req, response in zip(requests[1:], responses[1:]):
            self.assertFalse(response['result'].get('isError'), response)
            self.assertIn('Marker' + req['params']['arguments']['project'], response['result']['content'][0]['text'])

    def test_actual_harness_context_project_and_agent_argv(self):
        spec = importlib.util.spec_from_file_location('context_operand_harness', EXEC / 'harness.py')
        h = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(h)
        real_run = h._run
        calls = []
        def recorded(cmd, *args, **kwargs):
            calls.append(cmd)
            return real_run(cmd, *args, **kwargs)
        for project in ['ordinary', '--help', '--no-relay']:
            with self.subTest(project=project), mock.patch.object(h, 'project_name', return_value=project), mock.patch.object(h, '_run', side_effect=recorded):
                text = h.build_start_context(str(self.vault), agent='--help')
                self.assertIn('Marker' + project, text)
                self.assertEqual(calls[-1][-2:], ['--', project])
                self.assertIn('--agent=--help', calls[-1])


if __name__ == '__main__': unittest.main()
