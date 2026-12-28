import io
import unittest

from shelf import cli, config, models, server


class TestLog(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_events_and_filters(self):
        book = server.dispatch("POST", "/books",
                               {"title": "Dune", "author": "Herbert"})[1]
        member = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        server.dispatch("POST", "/loans",
                        {"book_id": book["id"], "member_id": member["id"]})
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        status, entries = server.dispatch("GET", "/log")
        self.assertEqual(status, 200)
        self.assertEqual([entry["what"] for entry in entries],
                         ["book 1 came back", "lent book 1 to member 1",
                          "added member 1", "added book 1"])
        self.assertEqual(len(server.dispatch("GET", "/log?kind=loans")[1]), 2)
        self.assertEqual(server.dispatch("GET", "/log?kind=wrong"),
                         (400, {"error": "kind must be books, members or loans"}))

    def test_clear_and_cli(self):
        server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        out = io.StringIO()
        self.assertEqual(cli.main(["log", "books"], out), 0)
        self.assertIn("added book", out.getvalue())
        status, answer = server.dispatch("POST", "/log/clear", {})
        self.assertEqual((status, answer["cleared"]), (200, 1))
        out = io.StringIO()
        cli.main(["log"], out)
        self.assertEqual(out.getvalue().strip(), "the log is empty")

    def test_log_limit_is_configurable(self):
        old_limit = config.LOG_LIMIT
        try:
            config.LOG_LIMIT = 1
            server.dispatch("POST", "/books", {"title": "one", "author": "a"})
            server.dispatch("POST", "/books", {"title": "two", "author": "b"})
            self.assertEqual(len(models.LOG), 1)
            self.assertEqual(models.LOG[0].what, "added book 2")
        finally:
            config.LOG_LIMIT = old_limit
