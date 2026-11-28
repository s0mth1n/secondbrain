"""Extractor CSV must roundtrip literal source paths and link fields."""
import csv
import io
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'execution/extract-wikilinks.sh'


class ExtractorCsvTests(unittest.TestCase):
    def test_quotes_commas_and_path_newlines_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for filename in ('plain.md', 'a,"quoted".md', 'line\nbreak.md'):
                with self.subTest(filename=filename):
                    note = root/filename
                    note.write_text('[[a,"quoted"|Label,"Q"]]\n[[ordinary|Alias]]\n')
                    run = subprocess.run(['bash', str(SCRIPT), str(note), 'csv'], capture_output=True, text=True, check=True)
                    rows = list(csv.reader(io.StringIO(run.stdout), strict=True))
                    self.assertEqual(rows, [[str(note), '1', 'a,"quoted"', 'Label,"Q"', '', ''],
                                            [str(note), '2', 'ordinary', 'Alias', '', '']])
                    alias = subprocess.run(['bash', str(SCRIPT), str(note), '--csv'], capture_output=True, text=True, check=True)
                    self.assertEqual(alias.stdout, run.stdout)

    def test_ordinary_bytes_and_directory_header_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); note = root/'note.md'; note.write_text('[[target|Alias]]\n')
            file = subprocess.run(['bash', str(SCRIPT), str(note), 'csv'], capture_output=True, text=True, check=True)
            self.assertEqual(file.stdout, '"' + str(note) + '","1","target","Alias","",""\n')
            directory = subprocess.run(['bash', str(SCRIPT), str(root), 'csv'], capture_output=True, text=True, check=True)
            self.assertEqual(directory.stdout, 'file,line,target,alias,section,block\n' + file.stdout)


if __name__ == '__main__':
    unittest.main()
