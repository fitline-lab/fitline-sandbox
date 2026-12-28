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

    def add(self, title, isbn):
        return post("/books", {"title": title, "author": "Herbert", "isbn": isbn})

    def test_a_book_has_an_isbn(self):
        status, data = self.add("Dune", "978-0 441172719")
        self.assertEqual((status, data["isbn"]), (201, "9780441172719"))
        self.book("Emma", "Austen")
        self.assertEqual([b["isbn"] for b in get("/books")[1]], ["9780441172719", None])
        status, found = get("/isbn?isbn=978-0441172719")
        self.assertEqual((status, found["id"]), (200, data["id"]))
        self.assertEqual(get("/isbn?isbn=1234567890"), (404, {"error": "no such book"}))

    def test_bad_and_taken_numbers_add_no_book(self):
        for bad in ["123456789", "abcdefghij", "", 9780441172719]:
            self.assertEqual(self.add("A", bad), (400, {"error": "that is not an isbn"}), bad)
        self.assertEqual(get("/books")[1], [])
        self.add("A", "0441172717")
        self.assertEqual(self.add("B", "0-441-17271-7"), (400, {"error": "the isbn is taken"}))
        self.assertEqual(len(get("/books")[1]), 1)
        self.setting("ISBN_LENGTHS", (3,))
        self.assertEqual(self.add("C", "123")[0], 201)

    def test_commands(self):
        code, lines = run("add-book", "Dune", "Herbert", "--isbn", "0-441-17271-7")
        self.assertEqual(code, 0, lines)
        book = get("/books")[1][0]
        self.assertEqual(book["isbn"], "0441172717")
        self.assertEqual(run("isbn", "0441172717"), (0, ["%d  Dune, by Herbert" % book["id"]]))
        self.assertEqual(run("isbn", "1234567890"), (1, ["no such book"]))
        self.assertEqual(run("add-book", "A", "B", "--isbn", "12"), (1, ["not added: that is not an isbn"]))
        self.assertEqual(len(get("/books")[1]), 1)
