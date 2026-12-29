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

    def shelf(self):
        return [self.book("Emma", "Austen"), self.book("dune", "Herbert"), self.book("Beloved", "morrison")]

    def ids(self, target):
        status, data = get(target)
        self.assertEqual(status, 200, data)
        return [b["id"] for b in data]

    def test_search_sort_and_availability(self):
        emma, dune, beloved = self.shelf()
        self.assertEqual(self.ids("/books?q=AUS"), [emma])
        self.assertEqual(self.ids("/books?q=e&sort=title"), [beloved, dune, emma])
        self.assertEqual(self.ids("/books?sort=author"), [emma, dune, beloved])
        m = self.member()
        self.assertEqual(self.lend(dune, m)[0], 201)
        self.assertEqual(self.ids("/books?available=yes"), [emma, beloved])
        self.assertEqual(self.ids("/books?available=no"), [dune])
        self.assertEqual([b["available"] for b in get("/books")[1]], [True, False, True])

    def test_pages(self):
        emma, dune, beloved = self.shelf()
        self.assertEqual(self.ids("/books?sort=title&per_page=2&page=2"), [emma])
        for bad in ["0", "51", "x"]:
            self.assertEqual(get("/books?per_page=" + bad),
                             (400, {"error": "per_page must be a number from 1 to 50"}))
        self.assertEqual(get("/books?sort=id"), (400, {"error": "sort must be title or author"}))
        self.assertEqual(get("/books?available=maybe"), (400, {"error": "available must be yes or no"}))

    def test_authors(self):
        self.shelf()
        self.book("Persuasion", "Austen")
        self.assertEqual(get("/authors"), (200, [{"author": "Austen", "books": 2},
            {"author": "Herbert", "books": 1}, {"author": "morrison", "books": 1}]))
        self.assertEqual(run("authors"), (0, ["Austen  2", "Herbert  1", "morrison  1"]))

    def test_commands(self):
        emma, dune, beloved = self.shelf()
        self.assertEqual(run("search", "dun"), (0, ["%d  dune, by Herbert" % dune]))
        self.assertEqual(run("search", "nothing", "here"), (0, ["no books found"]))
        self.assertEqual(run("books", "--sort", "title")[1][0], "%d  Beloved, by morrison" % beloved)
        self.assertEqual(run("books", "--sort", "id"), (1, ["sort must be title or author"]))
        self.lend(dune, self.member())
        self.assertEqual(run("books")[1][1], "%d  dune, by Herbert (out)" % dune)
        self.assertEqual(run("books", "--available")[1],
                         ["%d  Emma, by Austen" % emma, "%d  Beloved, by morrison" % beloved])
