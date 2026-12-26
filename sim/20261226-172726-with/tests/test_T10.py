import unittest

import io

from shelf import cli, models


class TestBooksCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_books(self):
        models.add_book("Dune", "Frank Herbert")
        out = io.StringIO()
        self.assertEqual(cli.main(["books"], out), 0)
        self.assertEqual(out.getvalue(), "1  Dune, by Frank Herbert\n")

    def test_listed_in_usage(self):
        out = io.StringIO()
        cli.main([], out)
        self.assertIn("books: list the books", out.getvalue())


if __name__ == "__main__":
    unittest.main()
