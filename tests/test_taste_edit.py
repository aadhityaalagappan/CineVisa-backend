import tempfile
import unittest
from pathlib import Path
from app.memory.store import TasteStore, edited_taste

class TasteEditTests(unittest.TestCase):
    def test_edit_persists_and_is_scoped(self):
        with tempfile.TemporaryDirectory() as d:
            store = TasteStore(str(Path(d)/'test.db'))
            data = dict(favorite_titles=[' A ', 'a'], disliked_titles=[], liked_traits=['Mystery'], disliked_traits=[])
            store.save('one', edited_taste(data))
            self.assertEqual(store.get('one').favorite_titles, ['A'])
            data['liked_traits'] = ['Romance']
            store.save('one', edited_taste(data))
            self.assertEqual(store.get('one').liked_traits, ['Romance'])
            self.assertIsNone(store.get('two'))
    def test_conflicting_preferences(self):
        with self.assertRaises(ValueError):
            edited_taste(dict(favorite_titles=[], disliked_titles=[], liked_traits=['Mystery'], disliked_traits=[' mystery ']))
    def test_empty_profile(self):
        self.assertEqual(edited_taste(dict(favorite_titles=[], disliked_titles=[], liked_traits=[], disliked_traits=[])).liked_traits, [])
