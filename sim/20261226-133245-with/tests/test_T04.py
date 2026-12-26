import unittest

from shelf import config, models, server


class TestPostBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_adds_book(self):
        status, data = server.dispatch(
            "POST", "/books", {"title": "Dune", "author": "Frank Herbert"}
        )
        self.assertEqual(status, 201)
        self.assertEqual(data, {
            "id": 1,
            "title": "Dune",
            "author": "Frank Herbert",
        })

    def test_empty_title_is_bad_request(self):
        status, data = server.dispatch(
            "POST", "/books", {"title": "", "author": "Frank Herbert"}
        )
        self.assertEqual(status, 400)
        self.assertEqual(len(models.BOOKS), 0)

    def test_title_over_maximum_length_is_bad_request(self):
        status, data = server.dispatch(
            "POST",
            "/books",
            {"title": "x" * (config.MAX_TITLE_LENGTH + 1), "author": "Author"},
        )
        self.assertEqual(status, 400)
        self.assertEqual(len(models.BOOKS), 0)


if __name__ == "__main__":
    unittest.main()
