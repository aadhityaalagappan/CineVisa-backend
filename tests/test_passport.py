import tempfile, os, unittest
from unittest.mock import patch
from app.memory import passport
from app.retrieval.semantic_retriever import diversify
from types import SimpleNamespace
class PassportTests(unittest.TestCase):
    def test_history_and_watchlist(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {"CINEVISA_PASSPORT_DB":d+"/test.sqlite3"}):
            passport.record("a","query",[{"movie":{"id":-3},"match":{"score":80}}])
            self.assertEqual(len(passport.history("a")),1)
            self.assertFalse(passport.save("b","-3","saved"))
            self.assertTrue(passport.save("a","-3","saved"))
            self.assertTrue(passport.save("a","-3","watched"))
            self.assertEqual(passport.watchlist("a")[0]["status"],"watched")
            passport.clear("a")
            self.assertEqual(passport.history("a"),[])
    def test_diversity_keeps_top(self):
        movies=[SimpleNamespace(original_language=l,language=l) for l in ["ko","ko","es","tr"]]
        result=diversify(movies,3)
        self.assertIs(result[0],movies[0]); self.assertEqual(len({m.original_language for m in result}),3)
