import io
import unittest

from shelf import cli, config, models, server


class TestReferenceBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def add_book(self):
        return server.dispatch(
            "POST", "/books", {"title": "Dune", "author": "Herbert"}
        )[1]

    def test_books_have_reference_flag_and_can_be_changed(self):
        book = self.add_book()
        self.assertFalse(book["reference"])
        status, changed = server.dispatch(
            "POST", "/books/reference", {"id": book["id"]}
        )
        self.assertEqual(status, 200)
        self.assertTrue(changed["reference"])
        self.assertEqual(
            server.dispatch("GET", "/books?reference=yes")[1], [changed]
        )

    def test_reference_book_cannot_be_lent(self):
        book = self.add_book()
        server.dispatch("POST", "/books/reference", {"id": book["id"]})
        server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertEqual(
            server.dispatch(
                "POST", "/loans", {"book_id": book["id"], "member_id": 1}
            ),
            (409, {"error": "the book stays in the library"}),
        )

    def test_reference_limit_is_configurable(self):
        old_limit = config.MAX_REFERENCE_BOOKS
        config.MAX_REFERENCE_BOOKS = 1
        try:
            first = self.add_book()
            second = server.dispatch(
                "POST", "/books", {"title": "Foundation", "author": "Asimov"}
            )[1]
            self.assertEqual(
                server.dispatch("POST", "/books/reference", {"id": first["id"]})[0],
                200,
            )
            self.assertEqual(
                server.dispatch("POST", "/books/reference", {"id": second["id"]}),
                (409, {"error": "too many reference books"}),
            )
        finally:
            config.MAX_REFERENCE_BOOKS = old_limit

    def test_commands_change_and_list_reference_books(self):
        book = self.add_book()
        out = io.StringIO()
        self.assertEqual(cli.main(["reference", str(book["id"])], out), 0)
        self.assertIn("book 1 stays in the library", out.getvalue())
        out = io.StringIO()
        cli.main(["references"], out)
        self.assertIn("(reference)", out.getvalue())
