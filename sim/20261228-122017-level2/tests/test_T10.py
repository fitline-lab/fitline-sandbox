import io
import unittest

from shelf import cli, config, models, server


class TestMemberEmail(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_create_normalizes_and_lists_email(self):
        status, member = server.dispatch("POST", "/members", {
            "name": "Ada", "email": " ADA@Example.Org "})
        self.assertEqual(status, 201)
        self.assertEqual(member["email"], "ada@example.org")
        self.assertEqual(server.dispatch("GET", "/members?email=ADA@example.org"),
                         (200, [member]))

    def test_bad_and_duplicate_email_are_rejected(self):
        server.dispatch("POST", "/members", {"name": "Ada", "email": "a@b"})
        for email in ("bad", "a b@c", "x@y@z"):
            self.assertEqual(server.dispatch("POST", "/members", {
                "name": "Other", "email": email}),
                             (400, {"error": "that is not an email address"}))
        self.assertEqual(server.dispatch("POST", "/members", {
            "name": "Other", "email": " A@B "}),
                         (400, {"error": "the email is taken"}))
        self.assertEqual(len(models.MEMBERS), 1)

    def test_set_email(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertEqual(server.dispatch("POST", "/members/email", {
            "id": member["id"], "email": " ADA@EXAMPLE.ORG "})[1]["email"],
                         "ada@example.org")
        self.assertEqual(server.dispatch("POST", "/members/email", {
            "id": 99, "email": "a@b"}), (404, {"error": "no such member"}))

    def test_cli_email_and_add_option(self):
        out = io.StringIO()
        self.assertEqual(cli.main(["add-member", "Ada", "Lovelace", "--email",
                                   "ADA@EXAMPLE.ORG"], out), 0)
        self.assertEqual(cli.main(["members"], out), 0)
        self.assertIn("1  Ada Lovelace <ada@example.org>", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["email", "1", "new@example.org"], out), 0)
        self.assertIn("member 1 has email new@example.org", out.getvalue())

    def test_email_length_setting_is_read_when_used(self):
        old = config.MAX_EMAIL_LENGTH
        try:
            config.MAX_EMAIL_LENGTH = 3
            self.assertEqual(server.dispatch("POST", "/members", {
                "name": "Ada", "email": "a@b"})[0], 201)
            config.MAX_EMAIL_LENGTH = 2
            self.assertEqual(server.dispatch("POST", "/members", {
                "name": "Other", "email": "a@b"})[0], 400)
        finally:
            config.MAX_EMAIL_LENGTH = old
