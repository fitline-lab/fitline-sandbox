import unittest

from shelf import models


class TestBook(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_book_returns_book_with_fields(self):
        book = models.add_book("Dune", "Frank Herbert")
        self.assertIsInstance(book, models.Book)
        self.assertEqual(book.id, 1)
        self.assertEqual(book.title, "Dune")
        self.assertEqual(book.author, "Frank Herbert")

    def test_add_book_stores_it(self):
        book = models.add_book("Dune", "Frank Herbert")
        self.assertEqual(models.BOOKS, [book])

    def test_ids_count_up(self):
        first = models.add_book("Dune", "Frank Herbert")
        second = models.add_book("Emma", "Jane Austen")
        self.assertEqual([first.id, second.id], [1, 2])
        self.assertEqual(len(models.BOOKS), 2)

    def test_reset_empties_books_and_ids_restart(self):
        models.add_book("Dune", "Frank Herbert")
        models.reset()
        self.assertEqual(models.BOOKS, [])
        self.assertEqual(models.add_book("Emma", "Jane Austen").id, 1)


if __name__ == "__main__":
    unittest.main()
