import io
import unittest

from shelf import cli, models


class TestBooksCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_books_prints_one_formatted_line_per_book(self):
        models.add_book("Dune", "Frank Herbert")
        models.add_book("Emma", "Jane Austen")
        output = io.StringIO()

        result = cli.main(["books"], output)

        self.assertEqual(result, 0)
        self.assertEqual(
            output.getvalue(),
            "1  Dune, by Frank Herbert\n2  Emma, by Jane Austen\n",
        )


if __name__ == "__main__":
    unittest.main()
