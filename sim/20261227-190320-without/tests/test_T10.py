import io
import unittest

from shelf import cli, models, server


class TestMemberEmail(unittest.TestCase):
    def setUp(self):
        models.reset()

    def post(self, path, body):
        return server.dispatch("POST", path, body)

    def test_normalizes_and_filters_email(self):
        status, member = self.post("/members", {"name": "Ada", "email": " Ada@Example.org "})
        self.assertEqual(status, 201)
        self.assertEqual(member["email"], "ada@example.org")
        self.assertEqual(server.dispatch("GET", "/members?email=ADA@example.org")[1], [member])

    def test_bad_or_taken_email_adds_nobody(self):
        for email in ("ada", "@x", "a@", "a@b@c", "a b@c", 5):
            self.assertEqual(self.post("/members", {"name": "Ada", "email": email})[0], 400)
        self.post("/members", {"name": "Ada", "email": "a@x"})
        self.assertEqual(self.post("/members", {"name": "Bo", "email": "A@X"}),
                         (400, {"error": "the email is taken"}))
        self.assertEqual(len(models.MEMBERS), 1)

    def test_set_email(self):
        first = self.post("/members", {"name": "Ada"})[1]["id"]
        second = self.post("/members", {"name": "Bo"})[1]["id"]
        self.assertEqual(self.post("/members/email", {"id": first, "email": "A@X"})[1]["email"], "a@x")
        self.assertEqual(self.post("/members/email", {"id": second, "email": "a@x"}),
                         (400, {"error": "the email is taken"}))
        self.assertEqual(self.post("/members/email", {"id": 99, "email": "c@x"}),
                         (404, {"error": "no such member"}))

    def test_commands(self):
        out = io.StringIO()
        self.assertEqual(cli.main(["add-member", "Ada", "--email", "A@X", "Lovelace"], out), 0)
        out.seek(0)
        self.assertEqual(out.read().strip(), "added member 1")
        out = io.StringIO()
        self.assertEqual(cli.main(["members"], out), 0)
        self.assertEqual(out.getvalue().strip(), "1  Ada Lovelace <a@x>")
        out = io.StringIO()
        self.assertEqual(cli.main(["email", "1", "b@x"], out), 0)
        self.assertEqual(out.getvalue().strip(), "member 1 has email b@x")
