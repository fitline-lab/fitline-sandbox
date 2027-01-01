import io
import unittest

from shelf import cli, models, server


class TestMemberEmail(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_member_email_is_normalized_and_unique(self):
        status, member = server.dispatch("POST", "/members", {
            "name": "Ada", "email": " Ada@Example.org "})
        self.assertEqual(status, 201)
        self.assertEqual(member["email"], "ada@example.org")
        self.assertEqual(server.dispatch("POST", "/members", {
            "name": "Bob", "email": "ADA@example.org"}),
                         (400, {"error": "the email is taken"}))

    def test_email_routes_and_filter(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        status, updated = server.dispatch("POST", "/members/email", {
            "id": member["id"], "email": " ADA@EXAMPLE.ORG "})
        self.assertEqual(status, 200)
        self.assertEqual(updated["email"], "ada@example.org")
        self.assertEqual(server.dispatch("GET", "/members?email=ADA@example.org")[1], [updated])

    def test_bad_email_does_not_add_member(self):
        self.assertEqual(server.dispatch("POST", "/members", {
            "name": "Ada", "email": "not an email"}),
                         (400, {"error": "that is not an email address"}))
        self.assertEqual(models.MEMBERS, [])

    def test_cli_email_features(self):
        out = io.StringIO()
        self.assertEqual(cli.main(["add-member", "Ada", "Lovelace", "--email",
                                   "ADA@EXAMPLE.ORG"], out), 0)
        self.assertIn("1  Ada Lovelace <ada@example.org>", cli_output())
        out = io.StringIO()
        self.assertEqual(cli.main(["email", "1", "new@example.org"], out), 0)
        self.assertEqual(out.getvalue(), "member 1 has email new@example.org\n")


def cli_output():
    out = io.StringIO()
    cli.main(["members"], out)
    return out.getvalue()
