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

    def rate(self, book, stars):
        return post("/books/rate", {"id": book, "stars": stars})

    def test_ratings_are_averaged_and_shown(self):
        x, y = self.book("X"), self.book("Y")
        self.assertEqual(self.rate(x, 4)[0], 200)
        self.rate(x, 4)
        status, data = self.rate(x, 3)
        self.assertEqual((status, data["rating"], data["ratings"]), (200, 3.7, 3))
        self.assertEqual([(b["rating"], b["ratings"]) for b in get("/books")[1]], [(3.7, 3), (None, 0)])

    def test_bad_ratings(self):
        x = self.book()
        for stars in [0, 6, "4", 2.5, None]:
            self.assertEqual(self.rate(x, stars), (400, {"error": "stars must be a number from 1 to 5"}), stars)
        self.assertEqual(self.rate(99, 3), (404, {"error": "no such book"}))
        self.setting("MAX_STARS", 10)
        self.assertEqual(self.rate(x, 6)[0], 200)

    def test_top_and_filter(self):
        a, b, c, d = self.book("A"), self.book("B"), self.book("C"), self.book("D")
        for book, stars in ((b, 5), (c, 3), (d, 5)):
            self.rate(book, stars)
        self.assertEqual([x["id"] for x in get("/books/top")[1]], [b, d, c])
        self.setting("TOP_COUNT", 2)
        self.assertEqual([x["id"] for x in get("/books/top")[1]], [b, d])
        self.assertEqual([x["id"] for x in get("/books?min_rating=4")[1]], [b, d])
        for bad in ["0", "6", "x"]:
            self.assertEqual(get("/books?min_rating=" + bad),
                             (400, {"error": "min_rating must be a number from 1 to 5"}))

    def test_commands(self):
        self.assertEqual(run("top"), (0, ["no rated books"]))
        x = self.book()
        self.assertEqual(run("rate", str(x), "5"), (0, ["book %d rated 5.0" % x]))
        self.assertEqual(run("rate", str(x), "4"), (0, ["book %d rated 4.5" % x]))
        self.assertEqual(run("top"), (0, ["%d  Dune, by Herbert *4.5" % x]))
        self.assertEqual(run("rate", "99", "4"), (1, ["no such book"]))
        self.assertEqual(run("rate", str(x), "9"), (1, ["stars must be a number from 1 to 5"]))
