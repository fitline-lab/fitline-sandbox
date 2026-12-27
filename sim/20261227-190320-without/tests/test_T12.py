import unittest

from shelf import models, server


class TestReferenceBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_reference_books_are_marked_and_cannot_be_lent(self):
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        status, answer = server.dispatch(
            "POST", "/books/reference", {"id": book["id"]}
        )
        self.assertEqual(status, 200)
        self.assertTrue(answer["reference"])
        self.assertEqual(
            server.dispatch(
                "POST",
                "/loans",
                {"book_id": book["id"], "member_id": member["id"]},
            ),
            (409, {"error": "the book stays in the library"}),
        )

    def test_reference_filter_pages_only_reference_books(self):
        _, first = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        server.dispatch("POST", "/books", {"title": "1984", "author": "Orwell"})
        server.dispatch("POST", "/books/reference", {"id": first["id"]})
        status, books = server.dispatch("GET", "/books?reference=yes")
        self.assertEqual(status, 200)
        self.assertEqual([book["id"] for book in books], [first["id"]])
