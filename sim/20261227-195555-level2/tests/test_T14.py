import io
import unittest

from shelf import cli, config, models, server


class TestLog(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_http_log_and_filters(self):
        book = server.dispatch("POST", "/books",
                               {"title": "Dune", "author": "Herbert"})[1]
        member = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        server.dispatch("POST", "/loans",
                        {"book_id": book["id"], "member_id": member["id"]})
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        entries = server.dispatch("GET", "/log")[1]
        self.assertEqual([entry["what"] for entry in entries],
                         ["book 1 came back", "lent book 1 to member 1",
                          "added member 1", "added book 1"])
        self.assertEqual(len(server.dispatch("GET", "/log?kind=loans")[1]), 2)
        self.assertEqual(server.dispatch("GET", "/log?kind=other"),
                         (400, {"error": "kind must be books, members or loans"}))

    def test_clear_and_limit(self):
        old_limit = config.LOG_LIMIT
        try:
            config.LOG_LIMIT = 2
            models.add_book("One", "Author")
            models.add_member("Ada")
            models.add_book("Two", "Author")
            self.assertEqual([entry["number"] for entry in server.dispatch("GET", "/log")[1]],
                             [3, 2])
            self.assertEqual(server.dispatch("POST", "/log/clear", {}),
                             (200, {"cleared": 2}))
            models.add_member("Bob")
            self.assertEqual(server.dispatch("GET", "/log")[1][0]["number"], 4)
        finally:
            config.LOG_LIMIT = old_limit

    def test_commands(self):
        models.add_book("Dune", "Herbert")
        out = io.StringIO()
        self.assertEqual(cli.main(["log"], out), 0)
        self.assertIn("1  added book 1", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["log", "wrong"], out), 1)
        self.assertIn("kind must be books, members or loans", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["clear-log"], out), 0)
        self.assertIn("cleared 1 entries", out.getvalue())
