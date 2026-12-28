import io
import unittest

from shelf import cli, config, models, server


class TestReferenceBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def add_book(self, title="Dune"):
        return server.dispatch(
            "POST", "/books", {"title": title, "author": "Herbert"}
        )[1]

    def test_books_have_reference_flag_and_can_be_filtered(self):
        book = self.add_book()
        status, answer = server.dispatch(
            "POST", "/books/reference", {"id": book["id"]}
        )
        self.assertEqual(status, 200)
        self.assertTrue(answer["reference"])
        self.assertEqual(
            server.dispatch("GET", "/books?reference=yes")[1],
            [answer],
        )
        self.assertEqual(server.dispatch("GET", "/books?reference=no")[1], [])

    def test_reference_books_cannot_be_lent(self):
        book = self.add_book()
        server.dispatch("POST", "/books/reference", {"id": book["id"]})
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertEqual(
            server.dispatch(
                "POST",
                "/loans",
                {"book_id": book["id"], "member_id": member["id"]},
            ),
            (409, {"error": "the book stays in the library"}),
        )

    def test_reference_limit_is_read_from_config(self):
        old_limit = config.MAX_REFERENCE_BOOKS
        try:
            config.MAX_REFERENCE_BOOKS = 1
            first = self.add_book("First")
            second = self.add_book("Second")
            self.assertEqual(
                server.dispatch(
                    "POST", "/books/reference", {"id": first["id"]}
                )[0],
                200,
            )
            self.assertEqual(
                server.dispatch(
                    "POST", "/books/reference", {"id": second["id"]}
                ),
                (409, {"error": "too many reference books"}),
            )
        finally:
            config.MAX_REFERENCE_BOOKS = old_limit

    def test_commands_mark_and_list_reference_books(self):
        book = self.add_book()
        out = io.StringIO()
        self.assertEqual(cli.main(["reference", str(book["id"])], out), 0)
        self.assertIn("book 1 stays in the library", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["books"], out), 0)
        self.assertIn("Dune, by Herbert (reference)", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["references"], out), 0)
        self.assertIn("1  Dune, by Herbert (reference)", out.getvalue())
