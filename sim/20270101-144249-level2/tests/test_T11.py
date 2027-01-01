import io
import unittest

from shelf import cli, models, server


class TestISBN(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_book_isbn_and_lookup(self):
        status, book = server.dispatch("POST", "/books", {
            "title": "Dune", "author": "Herbert", "isbn": "0123456789"
        })
        self.assertEqual(status, 201)
        self.assertEqual(book["isbn"], "0123456789")
        self.assertEqual(server.dispatch("GET", "/isbn?isbn=0123456789"), (200, book))

    def test_invalid_and_duplicate_isbn(self):
        self.assertEqual(server.dispatch("POST", "/books", {
            "title": "A", "author": "B", "isbn": 123
        })[1], {"error": "that is not an isbn"})
        server.dispatch("POST", "/books", {"title": "A", "author": "B", "isbn": "1234567890"})
        self.assertEqual(server.dispatch("POST", "/books", {
            "title": "C", "author": "D", "isbn": "1234567890"
        })[1], {"error": "the isbn is taken"})

    def test_cli_isbn(self):
        models.add_book("Dune", "Herbert", "1234567890")
        out = io.StringIO()
        self.assertEqual(cli.main(["isbn", "1234567890"], out), 0)
        self.assertIn("Dune, by Herbert", out.getvalue())
