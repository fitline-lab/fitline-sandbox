import unittest

from shelf import config, models, server


class TestCreateBook(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_creates_book(self):
        status, data = server.dispatch(
            "POST", "/books", {"title": "Dune", "author": "Frank Herbert"}
        )

        self.assertEqual(status, 201)
        self.assertEqual(data, {"id": 1, "title": "Dune", "author": "Frank Herbert"})

    def test_rejects_empty_title(self):
        status, data = server.dispatch("POST", "/books", {"title": "", "author": "A"})

        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "bad request"})

    def test_rejects_title_over_limit(self):
        status, data = server.dispatch(
            "POST",
            "/books",
            {"title": "A" * (config.MAX_TITLE_LENGTH + 1), "author": "A"},
        )

        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "bad request"})

    def test_rejects_missing_author(self):
        status, data = server.dispatch("POST", "/books", {"title": "Dune"})

        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "bad request"})


if __name__ == "__main__":
    unittest.main()
