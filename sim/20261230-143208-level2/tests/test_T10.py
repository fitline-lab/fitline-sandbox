import io
import unittest

from shelf import cli, models, server


class TestMemberEmails(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_member_email_is_normalized_and_listed(self):
        status, member = server.dispatch("POST", "/members", {
            "name": "Ada", "email": "  ADA@Example.ORG "})
        self.assertEqual(status, 201)
        self.assertEqual(member["email"], "ada@example.org")
        self.assertEqual(server.dispatch("GET", "/members?email=ADA@example.org")[1], [member])

    def test_email_validation_and_uniqueness(self):
        server.dispatch("POST", "/members", {"name": "Ada", "email": "a@x"})
        for email in ("bad", "a @x", "a@x@y", "@x", "a@"):
            status, data = server.dispatch("POST", "/members", {"name": "B", "email": email})
            self.assertEqual((status, data["error"]), (400, "that is not an email address"))
        self.assertEqual(server.dispatch("POST", "/members", {
            "name": "B", "email": " A@X "})[1]["error"], "the email is taken")

    def test_set_email(self):
        first = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        second = server.dispatch("POST", "/members", {"name": "Bob", "email": "b@x"})[1]
        self.assertEqual(server.dispatch("POST", "/members/email", {
            "id": first["id"], "email": " ADA@X "})[1]["email"], "ada@x")
        self.assertEqual(server.dispatch("POST", "/members/email", {
            "id": second["id"], "email": "ada@x"}), (400, {"error": "the email is taken"}))
        self.assertEqual(server.dispatch("POST", "/members/email", {
            "id": 99, "email": "x@y"}), (404, {"error": "no such member"}))

    def test_cli_email_and_member_listing(self):
        out = io.StringIO()
        self.assertEqual(cli.main(["add-member", "Ada", "Lovelace", "--email", "ADA@X"], out), 0)
        self.assertIn("added member 1", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["members"], out), 0)
        self.assertIn("1  Ada Lovelace <ada@x>", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["email", "1", "new@x"], out), 0)
        self.assertIn("member 1 has email new@x", out.getvalue())

