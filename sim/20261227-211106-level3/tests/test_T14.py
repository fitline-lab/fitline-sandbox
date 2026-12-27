import io
import unittest

from shelf import cli, config, models, server


class TestLog(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_successful_actions_are_logged_newest_first(self):
        book = server.dispatch("POST", "/books",
                               {"title": "Dune", "author": "Herbert"})[1]
        member = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        server.dispatch("POST", "/loans", {
            "book_id": book["id"], "member_id": member["id"],
        })
        server.dispatch("POST", "/returns", {"book_id": book["id"]})

        status, entries = server.dispatch("GET", "/log")
        self.assertEqual(status, 200)
        self.assertEqual([entry["what"] for entry in entries], [
            "book 1 came back",
            "lent book 1 to member 1",
            "added member 1",
            "added book 1",
        ])

    def test_log_filter_clear_and_limit(self):
        old_limit = config.LOG_LIMIT
        config.LOG_LIMIT = 2
        try:
            server.dispatch("POST", "/books",
                            {"title": "Dune", "author": "Herbert"})
            server.dispatch("POST", "/members", {"name": "Ada"})
            status, entries = server.dispatch("GET", "/log?kind=books")
            self.assertEqual((status, [entry["what"] for entry in entries]),
                             (200, ["added book 1"]))
            status, answer = server.dispatch("POST", "/log/clear", {})
            self.assertEqual((status, answer["cleared"]), (200, 2))
            self.assertEqual(server.dispatch("GET", "/log")[1], [])
        finally:
            config.LOG_LIMIT = old_limit

    def test_log_commands(self):
        cli.main(["add-book", "Dune", "Herbert"], io.StringIO())
        out = io.StringIO()
        self.assertEqual(cli.main(["log", "books"], out), 0)
        self.assertIn("  added book 1", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["log", "bad"], out), 1)
        self.assertIn("kind must be books, members or loans", out.getvalue())
        out = io.StringIO()
        cli.main(["clear-log"], out)
        self.assertIn("cleared 1 entries", out.getvalue())
