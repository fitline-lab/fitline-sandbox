import io
import unittest

from shelf import cli, models, server


class TestMemberEmail(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_create_and_filter_member_email(self):
        status, member = server.dispatch("POST", "/members", {
            "name": "Ada", "email": "  ADA@Example.org "})
        self.assertEqual(status, 201)
        self.assertEqual(member["email"], "ada@example.org")
        self.assertEqual(server.dispatch("GET", "/members?email=ADA@example.org")[1], [member])

    def test_email_validation_and_taken_addresses(self):
        server.dispatch("POST", "/members", {"name": "Ada", "email": "a@x"})
        before = len(models.MEMBERS)
        self.assertEqual(server.dispatch("POST", "/members", {
            "name": "Bob", "email": "bad address"})[1],
                         {"error": "that is not an email address"})
        self.assertEqual(server.dispatch("POST", "/members", {
            "name": "Bob", "email": "A@X"})[1], {"error": "the email is taken"})
        self.assertEqual(len(models.MEMBERS), before)

    def test_set_email_and_cli(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertEqual(server.dispatch("POST", "/members/email", {
            "id": member["id"], "email": " ADA@Example.org "})[1]["email"],
                         "ada@example.org")
        out = io.StringIO()
        self.assertEqual(cli.main(["members"], out), 0)
        self.assertIn("1  Ada <ada@example.org>", out.getvalue())

