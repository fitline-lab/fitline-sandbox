import io
import unittest

from shelf import cli, config, models, server


class TestLog(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_successful_changes_are_logged_newest_first(self):
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        status, entries = server.dispatch("GET", "/log")
        self.assertEqual(status, 200)
        self.assertEqual([entry["what"] for entry in entries], [
            "book 1 came back", "lent book 1 to member 1",
            "added member 1", "added book 1",
        ])
        self.assertEqual([entry["number"] for entry in entries], [4, 3, 2, 1])

    def test_log_filters_clear_and_limit(self):
        old_limit = config.LOG_LIMIT
        config.LOG_LIMIT = 2
        try:
            models.add_book("A", "A")
            models.add_member("A")
            self.assertEqual(server.dispatch("GET", "/log?kind=books")[1][0]["what"], "added book 1")
            self.assertEqual(len(server.dispatch("GET", "/log")[1]), 2)
            self.assertEqual(server.dispatch("POST", "/log/clear")[1], {"cleared": 2})
            models.add_book("B", "B")
            self.assertEqual(server.dispatch("GET", "/log")[1][0]["number"], 3)
            self.assertEqual(server.dispatch("GET", "/log?kind=bad"),
                             (400, {"error": "kind must be books, members or loans"}))
        finally:
            config.LOG_LIMIT = old_limit

    def test_cli_log_and_clear_log(self):
        out = io.StringIO()
        cli.main(["add-book", "Dune", "Herbert"], out)
        cli.main(["log"], out)
        self.assertIn("1  added book 1", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["clear-log"], out), 0)
        self.assertIn("cleared 1 entries", out.getvalue())


if __name__ == "__main__":
    unittest.main()
