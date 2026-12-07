import unittest

from shelf import config, models, server


class TestAddBook(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add(self):
        status, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Frank Herbert"})
        self.assertEqual(status, 201)
        self.assertEqual(book, {"id": 1, "title": "Dune", "author": "Frank Herbert"})
        self.assertEqual(len(models.BOOKS), 1)

    def test_bad_title(self):
        for title in ["", "x" * (config.MAX_TITLE_LENGTH + 1)]:
            status, _ = server.dispatch("POST", "/books", {"title": title})
            self.assertEqual(status, 400)
        self.assertEqual(models.BOOKS, [])


if __name__ == "__main__":
    unittest.main()
