"""Prebinding resolver must not turn ambiguity or patterns into a wrong edge."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'


class WikilinkIdentityTests(unittest.TestCase):
    def note(self, root, rel, text='Body'):
        p = root / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)
        return p

    def run_lookup(self, root, query):
        return subprocess.run(['bash', str(EXEC / 'resolve-wikilink.sh'), query, str(root / 'brain')], env=dict(os.environ, SECOND_BRAIN_DIR=str(root)), capture_output=True, text=True, timeout=4)

    def test_duplicate_basenames_refuse_exact_qualified_wins_and_missing_strict(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            a = self.note(root, 'brain/notes/shared.md'); b = self.note(root, 'brain/decisions/shared.md')
            for query in ['shared', 'shared.md', 'SHARED']:
                p = self.run_lookup(root, query)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertEqual(p.stdout, '')
                self.assertIn(str(a), p.stderr); self.assertIn(str(b), p.stderr)
            for query in ['brain/notes/shared.md', 'brain/notes/shared', 'notes/shared']:
                p = self.run_lookup(root, query)
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertEqual(p.stdout.strip(), str(a))
            self.assertEqual(self.run_lookup(root, 'absent/shared').returncode, 1)

    def test_each_metadata_tier_ambiguity_and_unique_compatibility(self):
        for kind, query, content in [('wiki_key', 'alias-key', '---\nwiki_key: alias-key\n---\n'), ('title', 'Exact Title', '---\ntitle: Exact Title\n---\n'), ('aliases', 'AKA', '---\naliases: [Other, AKA]\n---\n'), ('heading', 'Heading Here', '# Heading Here\n'), ('normalized-title', 'Spaced-Title', '---\ntitle: Spaced Title\n---\n')]:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as temp:
                root = Path(temp); a = self.note(root, 'brain/a.md', content)
                p = self.run_lookup(root, query)
                self.assertEqual((p.returncode, p.stdout.strip()), (0, str(a)), p.stderr)
                self.note(root, 'brain/b.md', content)
                p = self.run_lookup(root, query)
                self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
                self.assertEqual(p.stdout, '')

    def test_literal_patterns_filename_heading_and_normalized_name(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.note(root, 'brain/axb.md')
            self.assertEqual(self.run_lookup(root, 'a?b').returncode, 1)
            literal = self.note(root, 'brain/a?b.md')
            self.assertEqual(self.run_lookup(root, 'a?b').stdout.strip(), str(literal))
            self.note(root, 'brain/head.md', '# Number 123\n')
            self.assertEqual(self.run_lookup(root, 'Number .*').returncode, 1)
            exact = self.note(root, 'brain/literal.md', '# Number .*\n')
            self.assertEqual(self.run_lookup(root, 'Number .*').stdout.strip(), str(exact))
            late = self.note(root, 'brain/late.md', 'x' * 5000 + '\n# Late Heading\n')
            self.assertEqual(self.run_lookup(root, 'Late Heading').stdout.strip(), str(late))
            spaced = self.note(root, 'brain/space name.md')
            self.assertEqual(self.run_lookup(root, 'space-name').stdout.strip(), str(spaced))

    def test_priority_roots_containment_and_duplicate_same_realpath(self):
        with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryDirectory() as external:
            root = Path(temp)
            primary = self.note(root, 'brain/a.md', '---\ntitle: shared\n---\n')
            self.note(root, 'context/shared.md')
            self.assertEqual(self.run_lookup(root, 'shared').stdout.strip(), str(primary))
            target = self.note(root, 'brain/sub/unique.md')
            (root / 'brain/unique.md').symlink_to(target)
            self.assertEqual(self.run_lookup(root, 'unique').stdout.strip(), str(target))
            outside = Path(external) / 'outside.md'; outside.write_text('Body')
            (root / 'brain/outside.md').symlink_to(outside)
            self.assertEqual(self.run_lookup(root, 'outside').returncode, 1)

    def test_special_lookup_refuses_promptly_not_silent_absence(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); (root / 'brain').mkdir(); os.mkfifo(root / 'brain/pipe.md')
            for query in ['pipe', 'some-alias']:
                p = self.run_lookup(root, query)
                self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
                self.assertIn('unverified', p.stderr)
                self.assertEqual(p.stdout, '')

    def test_add_edge_ambiguity_before_note_or_git_mutation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.note(root, 'brain/notes/shared.md'); self.note(root, 'brain/decisions/shared.md')
            note = self.note(root, 'brain/source.md', '---\ntitle: Source\nlinks: []\n---\nBody\n')
            shutil.copytree(EXEC, root / 'execution', ignore=shutil.ignore_patterns('__pycache__'))
            subprocess.run(['git', 'init', '-q', temp], check=True)
            (root / 'staged.txt').write_text('keep'); subprocess.run(['git', '-C', temp, 'add', 'staged.txt'], check=True)
            original = note.read_bytes(); index = (root / '.git/index').read_bytes()
            p = subprocess.run(['bash', str(root / 'execution/add-edge.sh'), str(note), 'references', 'shared'], env=dict(os.environ, SECOND_BRAIN_DIR=temp), capture_output=True, text=True, timeout=5)
            self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
            self.assertIn('Ambiguous target', p.stderr)
            self.assertIn('not uniquely verified', p.stderr)
            self.assertEqual(note.read_bytes(), original)
            self.assertEqual((root / '.git/index').read_bytes(), index)


if __name__ == '__main__': unittest.main()
