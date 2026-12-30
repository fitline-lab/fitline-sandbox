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

    def what(self, target="/log"):
        status, data = get(target)
        self.assertEqual(status, 200, data)
        return [e["what"] for e in data]

    def happen(self):
        m, x = self.member(), self.book()
        self.lend(x, m)
        post("/returns", {"book_id": x})
        return m, x

    def test_the_newest_first(self):
        m, x = self.happen()
        self.assertEqual(self.what(), ["book %d came back" % x, "lent book %d to member %d" % (x, m),
                                       "added book %d" % x, "added member %d" % m])
        self.assertEqual([e["number"] for e in get("/log")[1]], [4, 3, 2, 1])
        self.assertEqual(self.what("/log?kind=books"), ["added book %d" % x])
        self.assertEqual(self.what("/log?kind=members"), ["added member %d" % m])
        self.assertEqual(len(self.what("/log?kind=loans")), 2)
        self.assertEqual(get("/log?kind=x"), (400, {"error": "kind must be books, members or loans"}))

    def test_limit_and_clear(self):
        self.setting("LOG_LIMIT", 2)
        self.happen()
        self.assertEqual([e["number"] for e in get("/log")[1]], [4, 3])
        self.assertEqual(post("/log/clear", {}), (200, {"cleared": 2}))
        self.assertEqual(self.what(), [])
        self.member("Bo")
        self.assertEqual([e["number"] for e in get("/log")[1]], [5])

    def test_nothing_refused_is_logged(self):
        post("/books", {"title": "A"})
        post("/members", {})
        self.assertEqual(self.what(), [])

    def test_commands(self):
        self.assertEqual(run("log"), (0, ["the log is empty"]))
        code, lines = run("add-member", "Ada")
        self.assertEqual(code, 0, lines)
        member = get("/members")[1][0]["id"]
        self.assertEqual(run("log"), (0, ["1  added member %d" % member]))
        self.assertEqual(run("log", "books"), (0, ["the log is empty"]))
        self.assertEqual(run("log", "x"), (1, ["kind must be books, members or loans"]))
        self.assertEqual(run("clear-log"), (0, ["cleared 1 entries"]))
        self.assertEqual(run("log"), (0, ["the log is empty"]))
