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

    def keep(self, book, **more):
        return post("/books/reference", dict(id=book, **more))

    def test_a_reference_book_stays(self):
        m, x, y = self.member(), self.book("X"), self.book("Y")
        status, data = self.keep(x)
        self.assertEqual((status, data["reference"]), (200, True))
        self.assertEqual(self.lend(x, m), (409, {"error": "the book stays in the library"}))
        self.assertEqual(get("/loans")[1], [])
        self.assertEqual([b["reference"] for b in get("/books")[1]], [True, False])
        self.assertEqual([b["id"] for b in get("/books?reference=yes")[1]], [x])
        self.assertEqual([b["id"] for b in get("/books?reference=no")[1]], [y])
        self.assertEqual(get("/books?reference=maybe"), (400, {"error": "reference must be yes or no"}))
        self.assertEqual(self.keep(x, reference=False)[1]["reference"], False)
        self.assertEqual(self.lend(x, m)[0], 201)

    def test_errors_and_limit(self):
        x, y = self.book("X"), self.book("Y")
        self.assertEqual(post("/books/reference", {}), (400, {"error": "id is needed"}))
        self.assertEqual(self.keep(99), (404, {"error": "no such book"}))
        self.lend(x, self.member())
        self.assertEqual(self.keep(x), (409, {"error": "the book is out"}))
        self.setting("MAX_REFERENCE_BOOKS", 0)
        self.assertEqual(self.keep(y), (409, {"error": "too many reference books"}))

    def test_commands(self):
        self.assertEqual(run("references"), (0, ["no reference books"]))
        x = self.book()
        self.assertEqual(run("reference", str(x)), (0, ["book %d stays in the library" % x]))
        self.assertEqual(run("references"), (0, ["%d  Dune, by Herbert (reference)" % x]))
        self.assertEqual(run("unreference", str(x)), (0, ["book %d can be lent" % x]))
        self.assertEqual(run("references"), (0, ["no reference books"]))
        self.assertEqual(run("reference", "99"), (1, ["no such book"]))
