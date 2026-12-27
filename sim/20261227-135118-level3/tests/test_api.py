import unittest

from shelf import models, server


class TestAPI(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_unknown_path_is_404(self):
        self.assertEqual(server.dispatch("GET", "/nothing"), (404, {"error": "not found"}))

    def test_a_book_is_lent_and_returned(self):
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        ids = {"book_id": book["id"], "member_id": member["id"]}
        self.assertEqual(server.dispatch("POST", "/loans", ids)[0], 201)
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": book["id"]})[0], 200)
