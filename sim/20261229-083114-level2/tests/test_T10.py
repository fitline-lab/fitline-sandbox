import io
import unittest

from shelf import cli, models, server


class TestMemberEmail(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_create_normalizes_and_lists_email(self):
        status, member = server.dispatch(
            "POST", "/members", {"name": "Ada", "email": "  ADA@Example.org "})
        self.assertEqual(status, 201)
        self.assertEqual(member["email"], "ada@example.org")
        self.assertEqual(server.dispatch("GET", "/members?email=ADA@example.org")[1], [member])

    def test_bad_or_taken_email_does_not_add_member(self):
        server.dispatch("POST", "/members", {"name": "Ada", "email": "a@b.org"})
        for email, message in (("bad", "that is not an email address"),
                               ("a@b.org", "the email is taken")):
            status, answer = server.dispatch("POST", "/members",
                                             {"name": "Grace", "email": email})
            self.assertEqual((status, answer), (400, {"error": message}))
        self.assertEqual(len(models.MEMBERS), 1)

    def test_update_email(self):
        _, first = server.dispatch("POST", "/members", {"name": "Ada"})
        _, second = server.dispatch("POST", "/members", {"name": "Grace", "email": "g@example.org"})
        self.assertEqual(server.dispatch("POST", "/members/email",
                                         {"id": first["id"], "email": "A@EXAMPLE.ORG"})[1]["email"],
                         "a@example.org")
        self.assertEqual(server.dispatch("POST", "/members/email",
                                         {"id": second["id"], "email": "a@example.org"}),
                         (400, {"error": "the email is taken"}))
        self.assertEqual(server.dispatch("POST", "/members/email",
                                         {"id": 99, "email": "x@y.z"}),
                         (404, {"error": "no such member"}))

    def test_cli_email_and_member_display(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        out = io.StringIO()
        self.assertEqual(cli.main(["email", str(member["id"]), " A@EXAMPLE.ORG "], out), 0)
        self.assertIn("member 1 has email a@example.org", out.getvalue())
        out = io.StringIO()
        cli.main(["members"], out)
        self.assertIn("1  Ada <a@example.org>", out.getvalue())

