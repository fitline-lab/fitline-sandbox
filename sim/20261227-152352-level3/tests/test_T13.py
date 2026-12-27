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

    def damage(self, text="torn page"):
        member, book = self.member(), self.book()
        self.assertEqual(self.lend(book, member)[0], 201)
        self.assertEqual(post("/returns", {"book_id": book, "damage": text})[0], 200)
        return member, book

    def test_a_damaged_book_waits_for_repair(self):
        m, x = self.damage(" torn page ")
        y = self.book("Emma")
        self.assertEqual([b["damage"] for b in get("/books")[1]], ["torn page", None])
        self.assertEqual([b["id"] for b in get("/books/damaged")[1]], [x])
        self.assertEqual(self.lend(x, m), (409, {"error": "the book is damaged"}))
        status, data = post("/books/repair", {"id": x})
        self.assertEqual((status, data["damage"]), (200, None))
        self.assertEqual(get("/books/damaged")[1], [])
        self.assertEqual(self.lend(x, m)[0], 201)
        self.assertEqual(post("/books/repair", {"id": y}), (409, {"error": "the book is not damaged"}))
        self.assertEqual(post("/books/repair", {"id": 99}), (404, {"error": "no such book"}))

    def test_bad_damage_returns_nothing(self):
        m, x = self.member(), self.book()
        self.lend(x, m)
        for bad in ["", "  ", "x" * 101, 5]:
            got = post("/returns", {"book_id": x, "damage": bad})
            self.assertEqual(got, (400, {"error": "damage must be a short text"}), bad)
        self.assertEqual(len(get("/loans")[1]), 1)
        self.setting("MAX_DAMAGE_LENGTH", 200)
        self.assertEqual(post("/returns", {"book_id": x, "damage": "x" * 101})[0], 200)

    def test_commands(self):
        self.assertEqual(run("damaged"), (0, ["no damaged books"]))
        x = self.damage()[1]
        self.assertEqual(run("damaged"), (0, ["%d  Dune, by Herbert (damaged)" % x]))
        self.assertEqual(run("repair", str(x)), (0, ["repaired book %d" % x]))
        self.assertEqual(run("repair", str(x)), (1, ["the book is not damaged"]))
        self.assertEqual(run("repair", "99"), (1, ["no such book"]))
