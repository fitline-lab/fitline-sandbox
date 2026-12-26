import unittest

from shelf import models


class TestAddBook(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_first_book_has_id_1(self):
        book = models.add_book("Dune", "Frank Herbert")
        self.assertEqual(book.id, 1)
        self.assertEqual(book.title, "Dune")
        self.assertEqual(book.author, "Frank Herbert")

    def test_ids_count_up_from_1(self):
        first = models.add_book("Dune", "Frank Herbert")
        second = models.add_book("Emma", "Jane Austen")
        self.assertEqual((first.id, second.id), (1, 2))
        self.assertEqual(models.BOOKS, [first, second])

    def test_reset_empties_books(self):
        models.add_book("Dune", "Frank Herbert")
        models.reset()
        self.assertEqual(models.BOOKS, [])
        self.assertEqual(models.add_book("Emma", "Jane Austen").id, 1)


if __name__ == "__main__":
    unittest.main()
