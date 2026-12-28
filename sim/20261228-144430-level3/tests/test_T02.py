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

    def test_loan_limit(self):
        m = self.member()
        books = [self.book("B%d" % i) for i in range(4)]
        for book in books[:3]:
            self.assertEqual(self.lend(book, m)[0], 201)
        self.assertEqual(self.lend(books[3], m), (409, {"error": "the member has too many loans"}))
        self.assertEqual(get("/members")[1][0]["loans"], 3)
        self.setting("MAX_LOANS", 4)
        self.assertEqual(self.lend(books[3], m)[0], 201)

    def test_suspended_member_cannot_borrow(self):
        a, b, book = self.member("Ada"), self.member("Bo"), self.book()
        status, data = post("/members/suspend", {"id": a})
        self.assertEqual((status, data["suspended"], data["loans"]), (200, True, 0))
        self.assertEqual([m["id"] for m in get("/members?suspended=yes")[1]], [a])
        self.assertEqual([m["suspended"] for m in get("/members")[1]], [True, False])
        self.assertEqual(self.lend(book, a), (409, {"error": "the member is suspended"}))
        self.assertEqual(post("/members/suspend", {"id": a, "suspended": False})[1]["suspended"], False)
        self.assertEqual(self.lend(book, a)[0], 201)
        self.assertEqual(post("/members/suspend", {}), (400, {"error": "id is needed"}))
        self.assertEqual(post("/members/suspend", {"id": b + 100}), (404, {"error": "no such member"}))

    def test_commands(self):
        m = self.member("Ada")
        self.assertEqual(run("suspend", str(m)), (0, ["member %d suspended" % m]))
        self.assertEqual(run("suspended"), (0, ["%d  Ada" % m]))
        self.assertEqual(run("members"), (0, ["%d  Ada (suspended)" % m]))
        self.assertEqual(run("unsuspend", str(m)), (0, ["member %d can borrow again" % m]))
        self.assertEqual(run("suspended"), (0, []))
        self.assertEqual(run("suspend", "99"), (1, ["no such member"]))
