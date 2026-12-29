import io
import unittest

from shelf import cli, config, models, server


class TestMemberEmails(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_normalize_and_filter(self):
        status, member = server.dispatch("POST", "/members", {"name": "Ada", "email": " ADA@Example.org "})
        self.assertEqual((status, member["email"]), (201, "ada@example.org"))
        self.assertEqual(server.dispatch("GET", "/members?email=ADA@example.org"), (200, [member]))

    def test_validation_and_taken_email(self):
        server.dispatch("POST", "/members", {"name": "Ada", "email": "a@x"})
        for email in ("bad", "a @x", "a@@x", "@x", "a@"):
            self.assertEqual(server.dispatch("POST", "/members", {"name": "X", "email": email}), (400, {"error": "that is not an email address"}))
        self.assertEqual(server.dispatch("POST", "/members", {"name": "X", "email": "A@X"})[0], 400)
        self.assertEqual(len(models.MEMBERS), 1)

    def test_update(self):
        _, first = server.dispatch("POST", "/members", {"name": "Ada"})
        _, second = server.dispatch("POST", "/members", {"name": "Bob", "email": "b@x"})
        self.assertEqual(server.dispatch("POST", "/members/email", {"id": first["id"], "email": " A@X "})[1]["email"], "a@x")
        self.assertEqual(server.dispatch("POST", "/members/email", {"id": second["id"], "email": "a@x"}), (400, {"error": "the email is taken"}))
        self.assertEqual(server.dispatch("POST", "/members/email", {"id": 99, "email": "a@x"}), (404, {"error": "no such member"}))

    def test_config_and_cli(self):
        old = config.MAX_EMAIL_LENGTH
        config.MAX_EMAIL_LENGTH = 3
        try:
            self.assertEqual(server.dispatch("POST", "/members", {"name": "A", "email": "a@xy"})[0], 400)
        finally:
            config.MAX_EMAIL_LENGTH = old
        out = io.StringIO()
        self.assertEqual(cli.main(["add-member", "Ada", "Lovelace", "--email", "ADA@X"], out), 0)
        out = io.StringIO()
        cli.main(["members"], out)
        self.assertIn("1  Ada Lovelace <ada@x>", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["email", "1", "new@x"], out), 0)
        self.assertIn("member 1 has email new@x", out.getvalue())
