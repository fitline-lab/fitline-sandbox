import io
import unittest

from shelf import cli, models, server


class TestMemberEmail(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_member_email_is_normalized_and_filterable(self):
        status, member = server.dispatch("POST", "/members", {
            "name": "Ada", "email": "  ADA@Example.ORG "})
        self.assertEqual(status, 201)
        self.assertEqual(member["email"], "ada@example.org")
        self.assertEqual(server.dispatch("GET", "/members?email=ADA%40EXAMPLE.ORG")[1], [member])

    def test_email_validation_and_uniqueness(self):
        server.dispatch("POST", "/members", {"name": "Ada", "email": "a@example.org"})
        self.assertEqual(server.dispatch("POST", "/members", {"name": "Bob", "email": "bad"})[1],
                         {"error": "that is not an email address"})
        self.assertEqual(server.dispatch("POST", "/members", {"name": "Bob", "email": "A@EXAMPLE.ORG"})[1],
                         {"error": "the email is taken"})

    def test_set_email_and_cli(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertEqual(server.dispatch("POST", "/members/email", {"id": member["id"], "email": " A@X.ORG "})[1]["email"], "a@x.org")
        out = io.StringIO()
        self.assertEqual(cli.main(["members"], out), 0)
        self.assertIn("1  Ada <a@x.org>", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["add-member", "Bob", "--email", "b@x.org"], out), 0)
        self.assertIn("added member 2", out.getvalue())

