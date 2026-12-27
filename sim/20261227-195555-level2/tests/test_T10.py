import io
import unittest

from shelf import cli, models, server


class TestMemberEmail(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_create_and_find_member_by_email(self):
        status, member = server.dispatch("POST", "/members", {
            "name": "Ada", "email": " Ada@Example.ORG "})
        self.assertEqual(status, 201)
        self.assertEqual(member["email"], "ada@example.org")
        self.assertEqual(server.dispatch("GET", "/members?email=ADA@example.org")[1], [member])

    def test_email_validation_and_taken(self):
        server.dispatch("POST", "/members", {"name": "Ada", "email": "a@b"})
        self.assertEqual(server.dispatch("POST", "/members", {"name": "Bob", "email": "bad"})[1],
                         {"error": "that is not an email address"})
        self.assertEqual(server.dispatch("POST", "/members", {"name": "Bob", "email": "A@B"})[1],
                         {"error": "the email is taken"})

    def test_set_email_and_cli(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        status, changed = server.dispatch("POST", "/members/email", {"id": member["id"], "email": "a@b"})
        self.assertEqual(status, 200)
        self.assertEqual(changed["email"], "a@b")
        out = io.StringIO()
        self.assertEqual(cli.main(["members"], out), 0)
        self.assertIn("1  Ada <a@b>", out.getvalue())

