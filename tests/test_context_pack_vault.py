"""ContextPack must traverse the caller-selected vault, not another home vault."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ContextPackVaultTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.home = self.base / 'home'
        self.selected = self.base / 'selected vault'
        self.other = self.home / 'secondbrain'
        for vault, marker in [(self.selected, 'SelectedOnlyMarker'), (self.other, 'OtherVaultMarker')]:
            p = vault / 'brain/notes/start.md'; p.parent.mkdir(parents=True)
            p.write_text('---\ntitle: Start\nlinks:\n  - target: neighbor\n    rel: related_to\n---\nStart ' + marker + '\n')
            (p.parent / 'neighbor.md').write_text('---\ntitle: Neighbor\n---\nNeighbor ' + marker + '\n')
        self.execution = self.selected / 'execution'; self.execution.mkdir()
        for name in ('sb', 'context-pack.sh'):
            shutil.copy2(ROOT / 'execution' / name, self.execution / name)
        self.env = {**os.environ, 'HOME': str(self.home), 'SECOND_BRAIN_DIR': str(self.selected)}

    def pack(self, start, env=None, cli=True):
        cmd = [str(self.execution / 'sb'), 'pack'] if cli else ['bash', str(self.execution / 'context-pack.sh')]
        return subprocess.run(cmd + [str(start)], env=env or self.env,
                              capture_output=True, text=True)

    def assert_selected(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Start SelectedOnlyMarker', result.stdout)
        self.assertIn('Neighbor SelectedOnlyMarker', result.stdout)
        self.assertNotIn('OtherVaultMarker', result.stdout)
        self.assertIn('Node: brain/notes/start.md', result.stdout)
        self.assertIn('Node: brain/notes/neighbor.md', result.stdout)

    def test_cli_relative_start_uses_selected_vault(self):
        self.assert_selected(self.pack('brain/notes/start.md'))

    def test_absolute_start_links_stay_in_selected_vault(self):
        self.assert_selected(self.pack(self.selected / 'brain/notes/start.md'))

    def test_direct_script_uses_its_repository_when_env_absent(self):
        env = dict(self.env); env.pop('SECOND_BRAIN_DIR')
        self.assert_selected(self.pack('brain/notes/start.md', env=env, cli=False))

    def test_missing_selected_start_does_not_fall_back_to_home(self):
        (self.selected / 'brain/notes/start.md').unlink()
        result = self.pack('brain/notes/start.md')
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('OtherVaultMarker', result.stdout)
        self.assertIn(str(self.selected), result.stderr)


if __name__ == '__main__':
    unittest.main()
