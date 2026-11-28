"""Closing-bracket partitions preserve legacy wiki matches without prefix retry."""
from pathlib import Path
import random
import re
import subprocess
import sys
import unittest

EXEC = Path(__file__).resolve().parents[1] / 'execution'
sys.path.insert(0, str(EXEC))
import indexer
LEGACY = r'\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]+)?\]\]'


class WikiClosedCostTests(unittest.TestCase):
    def test_seeded_differential_legacy_grammar(self):
        rng = random.Random(212)
        atoms = ['[', ']', '[[', ']]', '#', '|', 'a', 'b', '\n', '[[target]]',
                 '[[target#anchor|alias]]', '[[bad|]]', '[[bad#]]', '[[bad]']
        cases = ['[[a|b|]]', '[[a#b|c|]]', '[[a|]]', '[[#a[[good]]',
                 '[[[x]]]', '[[a]]]] [[b]]', '[' * 100 + 'a]b ]]']
        cases += [''.join(rng.choices(atoms, k=rng.randrange(30))) for _ in range(10000)]
        for body in cases:
            self.assertEqual(list(indexer.body_wiki_targets(body)), re.findall(LEGACY, body), repr(body))

    def test_long_failed_prefixes_with_closing_pair_finish(self):
        code = '''import sys
sys.path.insert(0, sys.argv[1])
import indexer
for suffix in ('a]b ]]', 'a|]]', '#bad ]]', 'a|b|]]'):
    text = '[' * 100000 + suffix
    got = list(indexer.body_wiki_targets(text))
    if suffix == 'a]b ]]': assert got == []
    else: assert len(got) <= 1
raw = '---\\ntitle: Existing\\ntags: [meta]\\nlinks:\\n  - target: brain/notes/explicit.md\\n---\\n' + '[' * 100000 + 'a]b ]]\\n#bodytag'
parsed = indexer.parse_note_metadata(raw, 'brain/notes/n.md')
assert parsed[-1] == [{'target': 'brain/notes/explicit.md'}]
assert parsed[5] == ['bodytag', 'meta']
'''
        result = subprocess.run([sys.executable, '-c', code, str(EXEC)], capture_output=True, text=True, timeout=3)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
