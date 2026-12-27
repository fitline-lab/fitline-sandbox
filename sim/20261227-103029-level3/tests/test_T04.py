import unittest

from shelf import config, models, routes, server


class TestAddBookRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_book(self):
        status, data = server.dispatch("POST", "/books", {"title": "Dune", "author": "Frank Herbert"})
        self.assertEqual(status, 201)
        self.assertEqual(data, {"id": 1, "title": "Dune", "author": "Frank Herbert"})

    def test_invalid_title_or_missing_author_is_bad_request(self):
        for body in ({"title": ""}, {"title": "x" * (config.MAX_TITLE_LENGTH + 1)}, {"title": "Dune"}):
            status, _ = server.dispatch("POST", "/books", body)
            self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
