import io
import unittest

from shelf import cli, models


class TestBooksCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue()

    def test_books_command_is_registered(self):
        self.assertIn("books", cli.COMMANDS)
        self.assertEqual(cli.COMMANDS["books"][1], "list the books")

    def test_books_lists_one_line_per_book(self):
        models.add_book("Dune", "Frank Herbert")
        models.add_book("Emma", "Jane Austen")
        code, text = self.run_cli("books")
        self.assertEqual(code, 0)
        self.assertEqual(
            text,
            "1  Dune, by Frank Herbert\n2  Emma, by Jane Austen\n",
        )

    def test_books_with_no_books_prints_nothing(self):
        code, text = self.run_cli("books")
        self.assertEqual(code, 0)
        self.assertEqual(text, "")

    def test_help_lists_books_command(self):
        code, text = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn("  books: list the books\n", text)


if __name__ == "__main__":
    unittest.main()
