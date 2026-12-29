import io
import unittest

from shelf import cli, config, models, server


class TestReferenceBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def add_book(self, title="Dune"):
        return server.dispatch("POST", "/books", {
            "title": title, "author": "Herbert"
        })[1]

    def test_reference_book_and_filter(self):
        book = self.add_book()
        self.assertEqual(server.dispatch("POST", "/books/reference",
                                         {"id": book["id"]})[1]["reference"], True)
        listed = server.dispatch("GET", "/books?reference=yes")[1]
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0]["id"], book["id"])
        self.assertTrue(listed[0]["reference"])
        self.assertEqual(server.dispatch("GET", "/books?reference=no")[1], [])

    def test_reference_book_cannot_be_lent(self):
        book = self.add_book()
        member = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        server.dispatch("POST", "/books/reference", {"id": book["id"]})
        status, data = server.dispatch("POST", "/loans", {
            "book_id": book["id"], "member_id": member["id"]
        })
        self.assertEqual((status, data), (409, {
            "error": "the book stays in the library"
        }))
        self.assertEqual(models.LOANS, [])

    def test_reference_limit_is_configurable(self):
        old_limit = config.MAX_REFERENCE_BOOKS
        try:
            config.MAX_REFERENCE_BOOKS = 1
            first, second = self.add_book("one"), self.add_book("two")
            self.assertEqual(server.dispatch("POST", "/books/reference",
                                             {"id": first["id"]})[0], 200)
            status, data = server.dispatch("POST", "/books/reference",
                                           {"id": second["id"]})
            self.assertEqual(status, 409)
            self.assertEqual(data["error"], "too many reference books")
        finally:
            config.MAX_REFERENCE_BOOKS = old_limit

    def test_reference_commands(self):
        book = self.add_book()
        output = io.StringIO()
        self.assertEqual(cli.main(["reference", str(book["id"])], output), 0)
        self.assertIn("book 1 stays in the library", output.getvalue())
        output = io.StringIO()
        cli.main(["references"], output)
        self.assertIn("(reference)", output.getvalue())
