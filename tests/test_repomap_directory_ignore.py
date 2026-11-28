"""Bounded root ignore-list directory patterns prune matching directories."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest import mock
EXEC=Path(__file__).resolve().parents[1]/'execution'
spec=importlib.util.spec_from_file_location('repomap_ignore',EXEC/'repomap.py')
repomap=importlib.util.module_from_spec(spec);spec.loader.exec_module(repomap)

class RepomapDirectoryIgnoreTests(unittest.TestCase):
    def test_trailing_slash_prunes_directories_not_same_named_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ['sub/deep/hidden.py','sub/visible.py','other/cache/hidden.py','cache/top.py','file/cache']:
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('def marker(): pass\n')
            # 'cache' is a built-in ignored name, use a distinct fixture name.
            for p in sorted(root.rglob('*'),reverse=True):
                if p.name=='cache':p.rename(p.with_name('omitdir'))
            (root/'.gitignore').write_text('sub/deep/\nomitdir/\n')
            opened=[];original=repomap.get_ast_skeleton
            def record(path):opened.append(Path(path).relative_to(root).as_posix());return original(path)
            with mock.patch.object(repomap,'get_ast_skeleton',side_effect=record):text=repomap.generate_repomap(tmp)
            self.assertNotIn('/deep',text);self.assertNotIn('hidden.py',text);self.assertIn('visible.py',text)
            self.assertIn('file/omitdir',opened);self.assertNotIn('sub/deep/hidden.py',opened)
            self.assertNotIn('other/omitdir/hidden.py',opened);self.assertNotIn('omitdir/top.py',opened)

    def test_directory_match_controls(self):
        self.assertTrue(repomap.is_ignored('sub/deep',True,['sub/deep/']))
        self.assertTrue(repomap.is_ignored('other/deep',True,['deep/']))
        self.assertFalse(repomap.is_ignored('sub/deep',False,['sub/deep/']))
        self.assertFalse(repomap.is_ignored('other/deep',True,['sub/deep/']))
        self.assertFalse(repomap.is_ignored('sub/deeper',True,['sub/deep/']))
        self.assertTrue(repomap.is_ignored('ignored.py',False,['ignored.py']))

    def test_wildcards_match_components_not_separators_git_control(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            subprocess.run(['git','init','-q',tmp],check=True)
            paths=['ab/hide.py','a/x/b/keep.py','sub/deep/hide.py','other/sub/deep/keep.py']
            for name in paths:
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('def marker(): pass\n')
            (root/'.gitignore').write_text('a*b/\nsub/*/\n')
            text=repomap.generate_repomap(tmp,max_depth=8)
            self.assertNotIn('hide.py',text);self.assertEqual(text.count('keep.py'),2)
            for path,ignored in [('ab',True),('a/x/b',False),('sub/deep',True),('other/sub/deep',False)]:
                with self.subTest(path=path):
                    self.assertEqual(repomap.is_ignored(path,True,['a*b/','sub/*/']),ignored)
                    r=subprocess.run(['git','-C',tmp,'check-ignore','--no-index',path+'/'],capture_output=True,text=True)
                    self.assertEqual(r.returncode==0,ignored)
            self.assertFalse(repomap.is_ignored('sub/deep/deeper',True,['sub/*/']))
            self.assertTrue(repomap.is_ignored('other/ab',True,['a*b/']))

    def test_negation_list_disables_new_directory_pruning_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ['neg/keep.py','sub/deep/keep.py','other/hide.py']:
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('def marker(): pass\n')
            for patterns in [['neg/','!neg/'],['!neg/','neg/'],['sub/','!sub/','sub/deep/'],['neg/','!unrelated']]:
                (root/'.gitignore').write_text('\n'.join(patterns)+'\n')
                text=repomap.generate_repomap(tmp)
                self.assertEqual(text.count('keep.py'),2,patterns)
                self.assertFalse(repomap.is_ignored('neg',True,patterns))
            self.assertTrue(repomap.is_ignored('other/hide.py',False,['*.py','!keep.py']))
            self.assertFalse(repomap.is_ignored('neg',True,['neg/','!keep.py']))

if __name__=='__main__':unittest.main()
