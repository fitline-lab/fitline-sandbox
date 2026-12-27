import unittest

from shelf import models, routes, server


class TestPostLoan(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_post_loans_lends_book_and_answers_201_with_loan(self):
        status, data = server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 2})
        self.assertEqual(status, 201)
        self.assertEqual(data, {"book_id": 1, "member_id": 2})
        self.assertEqual(models.LOANS, [models.Loan(1, 2)])

    def test_book_already_out_is_409_and_no_second_loan(self):
        server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 2})
        status, data = server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 3})
        self.assertEqual(status, 409)
        self.assertIn("error", data)
        self.assertEqual(models.LOANS, [models.Loan(1, 2)])

    def test_does_not_check_that_book_or_member_exists(self):
        status, data = server.dispatch("POST", "/loans", {"book_id": 99, "member_id": 98})
        self.assertEqual(status, 201)
        self.assertEqual(data, {"book_id": 99, "member_id": 98})

    def test_bad_body_is_400(self):
        bad_bodies = [
            None,
            {},
            {"book_id": 1},
            {"member_id": 2},
            {"book_id": "1", "member_id": 2},
            {"book_id": 1, "member_id": None},
            {"book_id": True, "member_id": 2},
            ["book_id", "member_id"],
        ]
        for body in bad_bodies:
            status, data = server.dispatch("POST", "/loans", body)
            self.assertEqual(status, 400, body)
            self.assertIn("error", data)
        self.assertEqual(models.LOANS, [])

    def test_loans_route_is_in_route_table(self):
        self.assertIn(("POST", "/loans", routes.post_loan), routes.ROUTES)


if __name__ == "__main__":
    unittest.main()
