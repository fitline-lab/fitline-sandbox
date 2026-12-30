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

    def test_update(self):
        x = self.book()
        status, data = post("/books/update", {"id": x, "title": "Dune 2", "tags": ["SF"]})
        self.assertEqual((status, data["title"], data["author"], data["tags"]), (200, "Dune 2", "Herbert", ["sf"]))
        self.assertEqual(post("/books/update", {"id": x}), (400, {"error": "nothing to change"}))
        self.assertEqual(post("/books/update", {"id": x, "title": ""}), (400, {"error": "title and author are needed"}))
        self.assertEqual(post("/books/update", {"id": x, "title": "t" * 201}), (400, {"error": "the title is too long"}))
        self.assertEqual(post("/books/update", {"id": x, "author": "New", "tags": ["a b"]})[0], 400)
        self.assertEqual(get("/books")[1][0]["author"], "Herbert")
        self.assertEqual(post("/books/update", {"id": 99, "title": "t"}), (404, {"error": "no such book"}))

    def test_remove(self):
        a, b = self.book("A"), self.book("B")
        status, data = post("/books/remove", {"id": b})
        self.assertEqual((status, data["title"]), (200, "B"))
        c = self.book("C")
        self.assertNotIn(c, (a, b))
        self.assertEqual([x["id"] for x in get("/books")[1]], [a, c])
        self.assertEqual(post("/books/remove", {"id": b}), (404, {"error": "no such book"}))
        post("/books/remove", {"id": a})
        self.assertEqual([x["title"] for x in get("/books/removed")[1]], ["A", "B"])
        self.setting("KEEP_REMOVED", 1)
        post("/books/remove", {"id": c})
        self.assertEqual([x["title"] for x in get("/books/removed")[1]], ["C"])

    def test_a_book_that_is_out_stays(self):
        x = self.book()
        self.lend(x, self.member())
        self.assertEqual(post("/books/remove", {"id": x}), (409, {"error": "the book is out"}))

    def test_commands(self):
        x = self.book()
        self.assertEqual(run("rename-book", str(x), "The", "Sequel"), (0, ["renamed book %d" % x]))
        self.assertEqual(get("/books")[1][0]["title"], "The Sequel")
        self.assertEqual(run("remove-book", str(x)), (0, ["removed book %d" % x]))
        self.assertEqual(run("remove-book", str(x)), (1, ["no such book"]))
        self.assertEqual(run("rename-book", str(x), "T"), (1, ["no such book"]))
