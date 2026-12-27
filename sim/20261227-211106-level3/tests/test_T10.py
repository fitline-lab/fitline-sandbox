import io
import unittest

from shelf import cli, config, models, server


class TestMemberEmail(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_create_normalizes_and_lists_email(self):
        status, member = server.dispatch("POST", "/members", {"name": "Ada", "email": " Ada@Example.ORG "})
        self.assertEqual(status, 201)
        self.assertEqual(member["email"], "ada@example.org")
        self.assertEqual(server.dispatch("GET", "/members?email=ADA@example.org")[1][0]["id"], member["id"])

    def test_bad_or_taken_email_does_not_add_member(self):
        server.dispatch("POST", "/members", {"name": "Ada", "email": "ada@example.org"})
        for email, message in (("bad", "that is not an email address"), (" ADA@EXAMPLE.ORG ", "the email is taken")):
            status, answer = server.dispatch("POST", "/members", {"name": "Grace", "email": email})
            self.assertEqual((status, answer), (400, {"error": message}))
        self.assertEqual(len(models.MEMBERS), 1)

    def test_set_email(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertEqual(server.dispatch("POST", "/members/email", {"id": member["id"], "email": " A@X "})[1]["email"], "a@x")
        self.assertEqual(server.dispatch("POST", "/members/email", {"id": 99, "email": "a@x"}), (404, {"error": "no such member"}))

    def test_email_limit_is_read_from_config(self):
        old = config.MAX_EMAIL_LENGTH
        config.MAX_EMAIL_LENGTH = 3
        try:
            self.assertEqual(server.dispatch("POST", "/members", {"name": "Ada", "email": "a@b"})[0], 201)
            self.assertEqual(server.dispatch("POST", "/members", {"name": "Grace", "email": "a@bc"})[0], 400)
        finally:
            config.MAX_EMAIL_LENGTH = old

    def test_cli_email_and_add_member_option(self):
        out = io.StringIO()
        self.assertEqual(cli.main(["add-member", "Ada", "Lovelace", "--email", "Ada@Example.org"], out), 0)
        self.assertEqual(cli.main(["members"], out), 0)
        self.assertIn("1  Ada Lovelace <ada@example.org>", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["email", "1", "NEW@example.org"], out), 0)
        self.assertIn("member 1 has email new@example.org", out.getvalue())
