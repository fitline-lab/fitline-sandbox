import unittest

from shelf import models


class TestBook(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_book_returns_book_with_id_from_one(self):
        book = models.add_book("Dune", "Frank Herbert")
        self.assertEqual(book, models.Book(1, "Dune", "Frank Herbert"))
        self.assertEqual(book.id, 1)
        self.assertEqual(book.title, "Dune")
        self.assertEqual(book.author, "Frank Herbert")

    def test_add_book_appends_and_counts_ids(self):
        first = models.add_book("Dune", "Frank Herbert")
        second = models.add_book("Emma", "Jane Austen")
        self.assertEqual([first, second], models.BOOKS)
        self.assertEqual([book.id for book in models.BOOKS], [1, 2])

    def test_reset_empties_books_and_ids_start_again(self):
        models.add_book("Dune", "Frank Herbert")
        self.assertIn(models.BOOKS, models.STORES)
        models.reset()
        self.assertEqual(models.BOOKS, [])
        self.assertEqual(models.add_book("Emma", "Jane Austen").id, 1)


if __name__ == "__main__":
    unittest.main()
