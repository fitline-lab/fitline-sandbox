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

    def test_tags_are_cleaned_and_shown(self):
        _, data = post("/books", {"title": "Dune", "author": "Herbert", "tags": [" SF ", "sf", "classic"]})
        self.assertEqual(data["tags"], ["sf", "classic"])
        self.book("Emma", "Austen")
        self.assertEqual([b["tags"] for b in get("/books")[1]], [["sf", "classic"], []])

    def test_bad_tags_add_no_book(self):
        for tags in ["sf", [1], [""], ["two words"], ["x" * 21]]:
            got = post("/books", {"title": "A", "author": "B", "tags": tags})
            self.assertEqual(got, (400, {"error": "tags must be a list of words"}), tags)
        got = post("/books", {"title": "A", "author": "B", "tags": list("abcdef")})
        self.assertEqual(got, (400, {"error": "too many tags"}))
        self.assertEqual(get("/books")[1], [])

    def test_filter_and_counts(self):
        a = self.book("A", "x", tags=["sf", "old"])
        self.book("B", "y")
        c = self.book("C", "z", tags=["sf"])
        self.assertEqual([b["id"] for b in get("/books?tag=SF")[1]], [a, c])
        self.assertEqual(get("/tags"), (200, [{"tag": "sf", "books": 2}, {"tag": "old", "books": 1}]))

    def test_settings(self):
        self.setting("MAX_TAGS", 1)
        self.assertEqual(post("/books", {"title": "A", "author": "B", "tags": ["a", "b"]})[0], 400)

    def test_commands(self):
        code, lines = run("add-book", "Dune", "Herbert", "--tag", "SF", "--tag", "old")
        self.assertEqual(code, 0, lines)
        self.assertRegex(lines[0], r"^added book \d+$")
        self.book("Emma", "Austen", tags=["old"])
        self.assertEqual(run("tags"), (0, ["old  2", "sf  1"]))
        code, lines = run("books", "--tag", "sf")
        self.assertEqual(len(lines), 1, lines)
        self.assertRegex(lines[0], r"^\d+  Dune, by Herbert \[sf, old\]$")
        self.assertEqual(run("add-book", "A", "B", "--tag", "two words"), (1, ["not added: tags must be a list of words"]))
