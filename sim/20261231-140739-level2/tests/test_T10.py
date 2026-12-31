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

    def add(self, name, email):
        return post("/members", {"name": name, "email": email})

    def test_a_member_has_an_address(self):
        status, data = self.add("Ada", " Ada@Example.org ")
        self.assertEqual((status, data["email"]), (201, "ada@example.org"))
        self.member("Bo")
        self.assertEqual([m["email"] for m in get("/members")[1]], ["ada@example.org", None])
        self.assertEqual([m["id"] for m in get("/members?email=ADA@example.org")[1]], [data["id"]])

    def test_bad_and_taken_addresses_add_nobody(self):
        for bad in ["ada", "@x", "a@", "a@b@c", "a b@c", 5]:
            self.assertEqual(self.add("Ada", bad), (400, {"error": "that is not an email address"}), bad)
        self.setting("MAX_EMAIL_LENGTH", 3)
        self.assertEqual(self.add("Ada", "ab@c")[0], 400)
        self.setting("MAX_EMAIL_LENGTH", 100)
        self.assertEqual(get("/members")[1], [])
        self.add("Ada", "a@x")
        self.assertEqual(self.add("Bo", "A@X"), (400, {"error": "the email is taken"}))
        self.assertEqual(len(get("/members")[1]), 1)

    def test_change(self):
        a, b = self.member("Ada"), self.member("Bo")
        status, data = post("/members/email", {"id": a, "email": "a@x"})
        self.assertEqual((status, data["email"]), (200, "a@x"))
        self.assertEqual(post("/members/email", {"id": a, "email": "A@x"})[0], 200)
        self.assertEqual(post("/members/email", {"id": b, "email": "a@x"}), (400, {"error": "the email is taken"}))
        self.assertEqual(post("/members/email", {"id": b}), (400, {"error": "that is not an email address"}))
        self.assertEqual(post("/members/email", {"id": 99, "email": "c@x"}), (404, {"error": "no such member"}))

    def test_commands(self):
        code, lines = run("add-member", "Ada", "--email", "a@x", "Lovelace")
        self.assertEqual(code, 0, lines)
        member = get("/members")[1][0]
        self.assertEqual((member["name"], member["email"]), ("Ada Lovelace", "a@x"))
        self.assertEqual(run("members"), (0, ["%d  Ada Lovelace <a@x>" % member["id"]]))
        self.assertEqual(run("add-member", "Bo", "--email", "a@x"), (1, ["not added: the email is taken"]))
        self.assertEqual(run("email", str(member["id"]), "b@x"), (0, ["member %d has email b@x" % member["id"]]))
        self.assertEqual(run("email", "99", "c@x"), (1, ["no such member"]))
        self.assertEqual(run("email", str(member["id"]), "nope"), (1, ["that is not an email address"]))
