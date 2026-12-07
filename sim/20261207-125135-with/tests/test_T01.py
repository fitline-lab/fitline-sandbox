import unittest

from shelf import models


class TestBookModel(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_book_gives_ids_from_one(self):
        first = models.add_book("Dune", "Frank Herbert")
        second = models.add_book("Emma", "Jane Austen")
        self.assertEqual((first.id, second.id), (1, 2))
        self.assertEqual(models.BOOKS, [first, second])

    def test_reset_empties_the_books(self):
        models.add_book("Dune", "Frank Herbert")
        models.reset()
        self.assertEqual(models.BOOKS, [])


if __name__ == "__main__":
    unittest.main()
