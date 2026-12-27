import unittest

from shelf import config, models, routes


class TestPostBook(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_adds_book(self):
        status, data = routes.post_book({"title": "Dune", "author": "Frank Herbert"}, {})
        self.assertEqual(status, 201)
        self.assertEqual(data, {"id": 1, "title": "Dune", "author": "Frank Herbert"})

    def test_rejects_empty_or_long_title_and_missing_author(self):
        cases = [
            {"title": "", "author": "Author"},
            {"title": "x" * (config.MAX_TITLE_LENGTH + 1), "author": "Author"},
            {"title": "Valid title"},
        ]
        for body in cases:
            with self.subTest(body=body):
                status, _ = routes.post_book(body, {})
                self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
