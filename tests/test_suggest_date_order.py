"""Supersession chronology cannot come from missing-date sentinel strings."""
import importlib.util
from pathlib import Path
import sys
import unittest

EXEC=Path(__file__).resolve().parents[1]/'execution'
sys.path.insert(0,str(EXEC))
spec=importlib.util.spec_from_file_location('suggest_dates',EXEC/'suggest-links.py')
suggest=importlib.util.module_from_spec(spec);spec.loader.exec_module(suggest)


class SuggestDateOrderTests(unittest.TestCase):
    def test_missing_invalid_and_real_date_order(self):
        cases=[('source.md','2026-01-01-target.md','related_to'),
               ('2026-02-01-source.md','target.md','related_to'),
               ('source.md','target.md','related_to'),
               ('2026-99-99-source.md','2026-01-01-target.md','related_to'),
               ('2026-02-01-source.md','2026-00-01-target.md','related_to'),
               ('2026-02-30-source.md','2026-01-01-target.md','related_to'),
               ('2026-02-01-source.md','2025-02-29-target.md','related_to'),
               ('2026-02-01-source.md','2026-01-01-target.md','supersedes'),
               ('2026-01-01-source.md','2026-02-01-target.md','related_to'),
               ('2026-01-01-source.md','2026-01-01-target.md','related_to'),
               ('2024-02-29-source.md','2024-02-28-target.md','supersedes')]
        for source,target,want in cases:
            with self.subTest(source=source,target=target):
                self.assertEqual(suggest.infer_predicate('DecisionRecord',source,'DecisionRecord',target,{'migration'}),want)

    def test_other_predicates_and_nonchronology_controls(self):
        self.assertEqual(suggest.infer_predicate('DecisionRecord','x','Concept','y',set()),'implements')
        self.assertEqual(suggest.infer_predicate('LessonRecord','x','DecisionRecord','y',set()),'references')
        self.assertEqual(suggest.infer_predicate('DecisionRecord','x','LessonRecord','y',set()),'references')
        self.assertEqual(suggest.infer_predicate('note','2026-02-01-x','DecisionRecord','2026-01-01-y',{'migration'}),'related_to')
        self.assertEqual(suggest.infer_predicate('DecisionRecord','2026-02-01-x','DecisionRecord','2026-01-01-y',set()),'related_to')


if __name__=='__main__':unittest.main()
