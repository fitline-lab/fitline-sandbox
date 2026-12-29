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

    def test_loans_have_dates(self):
        m, book = self.member(), self.book()
        status, data = self.lend(book, m, on="2026-03-01")
        self.assertEqual((status, data["lent"], data["due"], data["renewals"]), (201, "2026-03-01", "2026-03-15", 0))
        self.assertEqual(get("/loans")[1][0]["due"], "2026-03-15")

    def test_bad_date_lends_nothing(self):
        m, book = self.member(), self.book()
        for day in ["soon", "2026-13-01"]:
            self.assertEqual(self.lend(book, m, on=day), (400, {"error": "on must be a date, YYYY-MM-DD"}))
        self.assertEqual(get("/loans")[1], [])
        self.assertEqual(get("/loans/overdue?on=soon"), (400, {"error": "on must be a date, YYYY-MM-DD"}))

    def test_overdue_and_renew(self):
        m = self.member()
        a, b = self.book("A"), self.book("B")
        self.lend(a, m, on="2026-03-05")
        self.lend(b, m, on="2026-03-01")
        self.assertEqual(get("/loans/overdue?on=2026-03-15")[1], [])
        status, data = get("/loans/overdue?on=2026-03-21")
        self.assertEqual([(l["book_id"], l["days_late"]) for l in data], [(b, 6), (a, 2)])
        status, data = post("/loans/renew", {"book_id": b})
        self.assertEqual((status, data["due"], data["renewals"]), (200, "2026-03-29", 1))
        self.assertEqual(post("/loans/renew", {"book_id": b})[0], 200)
        self.assertEqual(post("/loans/renew", {"book_id": b}), (409, {"error": "no renewals left"}))
        self.assertEqual(post("/loans/renew", {"book_id": 99}), (404, {"error": "the book is not out"}))

    def test_commands(self):
        m, book = self.member(), self.book()
        self.lend(book, m, on="2026-03-01")
        self.assertEqual(run("overdue", "2026-03-10"), (0, ["nothing is overdue"]))
        self.assertEqual(run("overdue", "2026-03-18"),
                         (0, ["book %d  member %d  due 2026-03-15  3 days late" % (book, m)]))
        self.assertEqual(run("renew", str(book)), (0, ["due 2026-03-29"]))
        self.assertEqual(run("renew", "99"), (1, ["the book is not out"]))
