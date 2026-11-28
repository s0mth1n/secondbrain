"""The direct age formatter does not crash on arbitrary Python integers."""
import importlib.util,unittest
from pathlib import Path
from unittest import mock
E=Path(__file__).resolve().parents[1]/'execution'
s=importlib.util.spec_from_file_location('large_age',E/'heat.py');heat=importlib.util.module_from_spec(s);s.loader.exec_module(heat)
class LargeIntegerAgeTests(unittest.TestCase):
 def test_arbitrary_integers_outside_float_range_are_unknown(self):
  for value in (10**400,-10**400):
   with self.subTest(sign=value>0):self.assertEqual(heat.fmt_age(value),'age unknown')
 def test_regular_int_float_and_bool_stay_unchanged(self):
  with mock.patch.object(heat.time,'time',return_value=864000):
   for value,want in [(691200,'2d ago'),(691200.0,'2d ago'),(900000,'0d ago'),(False,'10d ago')]:
    with self.subTest(value=value):self.assertEqual(heat.fmt_age(value),want)
if __name__=='__main__':unittest.main()
