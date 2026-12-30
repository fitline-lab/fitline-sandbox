import io
import unittest

from shelf import cli, config, models, server


def get(target):
    return server.dispatch("GET", target)


def post(target, body):
    return server.dispatch("POST", target, body)


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out=out)
    return code, out.getvalue().splitlines()


class Test(unittest.TestCase):
    def setUp(self):
        models.reset()

    def setting(self, name, value):
        old = getattr(config, name)
        setattr(config, name, value)
        self.addCleanup(setattr, config, name, old)

    def book(self, title="Dune", author="Herbert", **more):
        status, data = post("/books", dict(title=title, author=author, **more))
        self.assertEqual(status, 201, data)
        return data["id"]

    def member(self, name="Ada"):
        status, data = post("/members", {"name": name})
        self.assertEqual(status, 201, data)
        return data["id"]

    def lend(self, book, member, **more):
        return post("/loans", dict(book_id=book, member_id=member, **more))

    def test_history(self):
        a, b = self.member("Ada"), self.member("Bo")
        x, y = self.book("X"), self.book("Y")
        self.lend(x, a, on="2026-03-01")
        self.assertEqual(post("/returns", {"book_id": x, "on": "soon"}),
                         (400, {"error": "on must be a date, YYYY-MM-DD"}))
        self.assertEqual(post("/returns", {"book_id": x, "on": "2026-03-04"})[0], 200)
        self.lend(y, a, on="2026-03-05")
        self.lend(x, b, on="2026-03-06")

        def rows(target):
            status, data = get(target)
            self.assertEqual(status, 200, data)
            return [(r["book_id"], r["member_id"], r["lent"], r["returned"]) for r in data]

        self.assertEqual(rows("/history?member_id=%d" % a),
                         [(y, a, "2026-03-05", None), (x, a, "2026-03-01", "2026-03-04")])
        self.assertEqual(rows("/history?book_id=%d" % x),
                         [(x, b, "2026-03-06", None), (x, a, "2026-03-01", "2026-03-04")])
        self.assertEqual(len(rows("/history")), 3)
        self.setting("HISTORY_LIMIT", 1)
        self.assertEqual(rows("/history"), [(x, b, "2026-03-06", None)])

    def test_stats(self):
        m = self.member()
        x, y, z = self.book("X"), self.book("Y"), self.book("Z")
        for book, times in ((x, 1), (y, 2)):
            for _ in range(times):
                self.lend(book, m)
                post("/returns", {"book_id": book})
        self.lend(z, m)
        status, data = get("/stats")
        self.assertEqual((status, data["books"], data["members"], data["loans"], data["returns"]), (200, 3, 1, 1, 3))
        self.assertEqual([(p["book_id"], p["title"], p["loans"]) for p in data["popular"]],
                         [(y, "Y", 2), (x, "X", 1), (z, "Z", 1)])
        self.setting("POPULAR_COUNT", 1)
        self.assertEqual(len(get("/stats")[1]["popular"]), 1)

    def test_commands(self):
        m, x, y = self.member(), self.book("X"), self.book("Y")
        self.lend(x, m, on="2026-03-01")
        post("/returns", {"book_id": x, "on": "2026-03-02"})
        self.lend(y, m, on="2026-03-03")
        self.assertEqual(run("history", str(m)),
                         (0, ["2026-03-03  book %d  still out" % y, "2026-03-01  book %d  returned 2026-03-02" % x]))
        self.assertEqual(run("history", "99"), (1, ["no such member"]))
        self.assertEqual(run("stats"), (0, ["books 2  members 1  loans 1  returns 1"]))
