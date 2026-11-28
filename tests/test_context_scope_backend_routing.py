"""Complex scope syntax always uses the canonical Python YAML scanner."""
import importlib.util
from pathlib import Path
import unittest
from unittest import mock
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('routed_scope',EXEC/'context.py')
ctx=importlib.util.module_from_spec(spec);spec.loader.exec_module(ctx)

class ScopeBackendRoutingTests(unittest.TestCase):
    def test_reported_disagreements_use_python_semantics(self):
        import yaml
        variants=['scope:\n  ...\t"','scope:\n  \n  :yes}!!int...\ud7ff...\t"',"scope:\n  ...\u2028\n  \n  '\t\"",'scope:\t\n  ...yes\n  yesé%YAML 1.1---\rscope:!!str']
        for source in variants:
            with self.subTest(source=source):
                with mock.patch.object(yaml,'CSafeLoader',yaml.SafeLoader,create=True):expected=ctx._fallback_startup_scope(source)
                self.assertEqual(ctx._fallback_startup_scope(source),expected)

    def test_acceleration_is_only_restricted_word_space_subset(self):
        import yaml
        original=yaml.parse
        for source,simple in [('scope:\n  aster',True),('scope:\n  '+'  w\n'*500,True),('scope:\n  "aster"',True),('scope: |\n  aster',True),('scope:\n  äster',True),('scope:\n  aster.team',False)]:
            with self.subTest(source=source[:30]),mock.patch.object(yaml,'parse',wraps=original) as parse:
                ctx._fallback_startup_scope(source)
                self.assertIs(parse.call_args.kwargs['Loader'],getattr(yaml,'CSafeLoader',yaml.SafeLoader) if simple else yaml.SafeLoader)

if __name__=='__main__':unittest.main()
