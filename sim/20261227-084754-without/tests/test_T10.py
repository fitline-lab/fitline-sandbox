import io
import unittest

from shelf import cli, models


class TestBooksCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_lists_one_line_per_book(self):
        models.add_book("Dune", "Frank Herbert")
        models.add_book("Emma", "Jane Austen")
        out = io.StringIO()
        self.assertEqual(cli.main(["books"], out), 0)
        self.assertEqual(
            out.getvalue(),
            "1  Dune, by Frank Herbert\n2  Emma, by Jane Austen\n",
        )

    def test_prints_nothing_when_there_are_no_books(self):
        out = io.StringIO()
        self.assertEqual(cli.main(["books"], out), 0)
        self.assertEqual(out.getvalue(), "")

    def test_help_lists_books_command(self):
        out = io.StringIO()
        cli.main([], out)
        self.assertIn("  books: list the books\n", out.getvalue())


if __name__ == "__main__":
    unittest.main()
