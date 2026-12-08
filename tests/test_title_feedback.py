import unittest, tempfile, os
from unittest.mock import patch
from app.memory import passport
class FeedbackTests(unittest.TestCase):
 def test_scope(self):
  with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {'CINEVISA_PASSPORT_DB':d+'/test.db'}):
   passport.record_feedback('u','s','1','Not relevant')
   passport.record_feedback('u','s','2',"Don't recommend again")
   passport.record_feedback('u','s','3','Watched · enjoyed')
   self.assertEqual(passport.excluded_ids('u','s'),{'1','2','3'})
   self.assertEqual(passport.excluded_ids('u','new'),{'2','3'})
   self.assertEqual(passport.excluded_ids('other','s'),set())
   passport.clear('u')
   self.assertEqual(passport.excluded_ids('u','s'),set())
