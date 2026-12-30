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

    def setUp(self):
        super().setUp()
        self.a, self.b, self.c = self.member("Ada"), self.member("Bo"), self.member("Cy")
        self.x = self.book()

    def hold(self, member, book=None):
        return post("/holds", {"book_id": book or self.x, "member_id": member})

    def test_the_queue(self):
        self.assertEqual(self.hold(self.b), (409, {"error": "the book is available"}))
        self.lend(self.x, self.a)
        self.assertEqual(self.hold(self.a), (409, {"error": "the member has the book"}))
        status, data = self.hold(self.b)
        self.assertEqual((status, data["position"]), (201, 1))
        self.assertEqual(self.hold(self.c)[1]["position"], 2)
        self.assertEqual(self.hold(self.c), (409, {"error": "already on hold"}))
        self.assertEqual([h["member_id"] for h in get("/holds?book_id=%d" % self.x)[1]], [self.b, self.c])
        status, data = post("/returns", {"book_id": self.x})
        self.assertEqual((status, data["next_member"]), (200, self.b))
        self.assertEqual(self.lend(self.x, self.c), (409, {"error": "the book is on hold for another member"}))
        self.assertEqual(self.lend(self.x, self.b)[0], 201)
        self.assertEqual([h["member_id"] for h in get("/holds?book_id=%d" % self.x)[1]], [self.c])

    def test_cancel_and_errors(self):
        self.lend(self.x, self.a)
        self.hold(self.b)
        self.assertEqual(post("/holds/cancel", {"book_id": self.x, "member_id": self.b})[0], 200)
        self.assertEqual(post("/holds/cancel", {"book_id": self.x, "member_id": self.b}), (404, {"error": "no such hold"}))
        self.assertIsNone(post("/returns", {"book_id": self.x})[1]["next_member"])
        self.assertEqual(post("/holds", {}), (400, {"error": "book_id and member_id are needed"}))
        self.assertEqual(self.hold(self.a, 99), (404, {"error": "no such book"}))
        self.assertEqual(self.hold(99), (404, {"error": "no such member"}))
        self.assertEqual(get("/holds?book_id=99"), (404, {"error": "no such book"}))

    def test_limit_and_suspended(self):
        self.setting("MAX_HOLDS", 1)
        y = self.book("Emma")
        self.lend(self.x, self.a)
        self.lend(y, self.a)
        post("/members/suspend", {"id": self.c})
        self.assertEqual(self.hold(self.c), (409, {"error": "the member is suspended"}))
        self.assertEqual(self.hold(self.b)[0], 201)
        self.assertEqual(self.hold(self.b, y), (409, {"error": "the member has too many holds"}))

    def test_commands(self):
        x, b = str(self.x), str(self.b)
        self.assertEqual(run("hold", x, b), (1, ["the book is available"]))
        self.lend(self.x, self.a)
        self.assertEqual(run("holds", x), (0, ["no holds"]))
        self.assertEqual(run("hold", x, b), (0, ["hold 1"]))
        self.assertEqual(run("holds", x), (0, ["1  member %s" % b]))
        self.assertEqual(run("holds", "99"), (1, ["no such book"]))
