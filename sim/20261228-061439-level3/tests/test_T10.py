import io
import unittest

from shelf import cli, models, server


class TestMemberEmails(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_create_normalizes_and_lists_by_email(self):
        status, member = server.dispatch("POST", "/members", {
            "name": "Ada", "email": " ADA@Example.org "})
        self.assertEqual(status, 201)
        self.assertEqual(member["email"], "ada@example.org")
        self.assertEqual(server.dispatch("GET", "/members?email=ADA%40EXAMPLE.ORG")[1], [member])

    def test_email_is_required_and_unique(self):
        server.dispatch("POST", "/members", {"name": "Ada", "email": "a@x"})
        status, data = server.dispatch("POST", "/members", {"name": "Bob", "email": " A@X "})
        self.assertEqual((status, data), (400, {"error": "the email is taken"}))
        status, data = server.dispatch("POST", "/members/email", {"id": 1})
        self.assertEqual((status, data), (400, {"error": "that is not an email address"}))

    def test_can_set_email_and_cli_prints_it(self):
        server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertEqual(server.dispatch("POST", "/members/email", {
            "id": 1, "email": "ada@example.org"})[0], 200)
        out = io.StringIO()
        self.assertEqual(cli.main(["members"], out), 0)
        self.assertIn("1  Ada <ada@example.org>", out.getvalue())

