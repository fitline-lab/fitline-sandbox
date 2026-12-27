import io
import unittest

from shelf import cli, config, models, server


class TestLog(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.old_limit = config.LOG_LIMIT

    def tearDown(self):
        config.LOG_LIMIT = self.old_limit

    def test_http_log_filter_clear_and_numbers_continue(self):
        server.dispatch("POST", "/books", {"title": "A", "author": "B"})
        server.dispatch("POST", "/members", {"name": "M"})
        server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 1})
        self.assertEqual(server.dispatch("GET", "/log?kind=members")[1][0]["what"], "added member 1")
        self.assertEqual(server.dispatch("GET", "/log?kind=bad"),
                         (400, {"error": "kind must be books, members or loans"}))
        self.assertEqual(server.dispatch("POST", "/log/clear"), (200, {"cleared": 3}))
        server.dispatch("POST", "/books", {"title": "C", "author": "D"})
        self.assertEqual(server.dispatch("GET", "/log")[1][0]["number"], 4)

    def test_limit_keeps_newest(self):
        config.LOG_LIMIT = 2
        models.add_book("A", "B")
        models.add_book("C", "D")
        models.add_book("E", "F")
        self.assertEqual([e.number for e in models.LOG], [2, 3])

    def test_cli_log_and_clear(self):
        models.add_member("Ada")
        out = io.StringIO()
        self.assertEqual(cli.main(["log"], out), 0)
        self.assertIn("1  added member 1", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["log", "wrong"], out), 1)
        self.assertEqual(out.getvalue().strip(), "kind must be books, members or loans")
        out = io.StringIO()
        cli.main(["clear-log"], out)
        self.assertEqual(out.getvalue().strip(), "cleared 1 entries")
