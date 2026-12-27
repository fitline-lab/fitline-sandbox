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

    def late(self, days_back, member=None):
        member = member or self.member()
        book = self.book()
        self.assertEqual(self.lend(book, member, on="2026-03-01")[0], 201)
        status, data = post("/returns", {"book_id": book, "on": days_back})
        self.assertEqual(status, 200, data)
        return member, data["fine"]

    def test_fines(self):
        self.assertEqual(self.late("2026-03-15")[1], 0)
        m, fine = self.late("2026-03-19")
        self.assertEqual(fine, 100)
        self.assertEqual(self.late("2027-03-01", m)[1], 1000)
        owes = {x["id"]: x["owes"] for x in get("/members")[1]}
        self.assertEqual(owes[m], 1100)
        other = self.late("2026-03-16")[0]
        self.assertEqual(get("/fines"), (200, [{"member_id": m, "name": "Ada", "owes": 1100},
                                              {"member_id": other, "name": "Ada", "owes": 25}]))

    def test_bad_date_returns_nothing(self):
        m, book = self.member(), self.book()
        self.lend(book, m)
        self.assertEqual(post("/returns", {"book_id": book, "on": "soon"}),
                         (400, {"error": "on must be a date, YYYY-MM-DD"}))
        self.assertEqual(len(get("/loans")[1]), 1)

    def test_payments(self):
        m = self.late("2026-03-19")[0]
        for amount in [0, -1, "5", 1.5, None]:
            self.assertEqual(post("/payments", {"member_id": m, "amount": amount}),
                             (400, {"error": "amount must be a whole number above 0"}), amount)
        self.assertEqual(post("/payments", {"member_id": m, "amount": 101}),
                         (400, {"error": "that is more than the member owes"}))
        self.assertEqual(post("/payments", {"member_id": 99, "amount": 1}), (404, {"error": "no such member"}))
        status, data = post("/payments", {"member_id": m, "amount": 40})
        self.assertEqual((status, data["owes"]), (200, 60))

    def test_commands(self):
        self.assertEqual(run("fines"), (0, ["no fines"]))
        m = self.late("2026-03-19")[0]
        self.assertEqual(run("fines"), (0, ["%d  Ada  100" % m]))
        self.assertEqual(run("members"), (0, ["%d  Ada owes 100" % m]))
        self.assertEqual(run("pay", str(m), "30"), (0, ["member %d owes 70" % m]))
        self.assertEqual(run("pay", str(m), "71"), (1, ["that is more than the member owes"]))
        self.assertEqual(run("pay", "99", "1"), (1, ["no such member"]))
