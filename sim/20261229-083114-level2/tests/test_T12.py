import io
import unittest

from shelf import cli, config, models, server


class TestReferenceBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_reference_book_is_reported_and_cannot_be_lent(self):
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        status, answer = server.dispatch(
            "POST", "/books/reference", {"id": book["id"]}
        )
        self.assertEqual(status, 200)
        self.assertTrue(answer["reference"])
        self.assertEqual(server.dispatch("GET", "/books?reference=yes")[1], [answer])

        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertEqual(
            server.dispatch(
                "POST",
                "/loans",
                {"book_id": book["id"], "member_id": member["id"]},
            ),
            (409, {"error": "the book stays in the library"}),
        )

    def test_reference_filter_pages_and_limit(self):
        old_limit = config.MAX_REFERENCE_BOOKS
        config.MAX_REFERENCE_BOOKS = 1
        try:
            first = models.add_book("One", "Author")
            second = models.add_book("Two", "Author")
            self.assertEqual(server.dispatch("POST", "/books/reference", {"id": first.id})[0], 200)
            self.assertEqual(
                server.dispatch("POST", "/books/reference", {"id": second.id})[1],
                {"error": "too many reference books"},
            )
            self.assertEqual(
                server.dispatch("GET", "/books?reference=maybe"),
                (400, {"error": "reference must be yes or no"}),
            )
        finally:
            config.MAX_REFERENCE_BOOKS = old_limit

    def test_reference_commands(self):
        models.add_book("Dune", "Herbert")
        out = io.StringIO()
        self.assertEqual(cli.main(["reference", "1"], out), 0)
        self.assertIn("book 1 stays in the library", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["references"], out), 0)
        self.assertIn("(reference)", out.getvalue())
