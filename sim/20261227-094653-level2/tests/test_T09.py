import unittest

from shelf import models, routes, server


class TestReturnBook(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_returns_the_ended_loan(self):
        models.borrow(1, 7)
        status, data = server.dispatch("POST", "/returns", {"book_id": 1})
        self.assertEqual(status, 200)
        self.assertEqual(data, {"book_id": 1, "member_id": 7})

    def test_book_is_no_longer_out(self):
        models.borrow(1, 7)
        server.dispatch("POST", "/returns", {"book_id": 1})
        self.assertEqual(models.LOANS, [])
        status, _ = server.dispatch("POST", "/returns", {"book_id": 1})
        self.assertEqual(status, 404)

    def test_book_not_out_is_404(self):
        status, data = server.dispatch("POST", "/returns", {"book_id": 3})
        self.assertEqual(status, 404)
        self.assertIn("error", data)

    def test_only_the_returned_loan_ends(self):
        models.borrow(1, 7)
        models.borrow(2, 8)
        server.dispatch("POST", "/returns", {"book_id": 1})
        self.assertEqual(models.LOANS, [models.Loan(2, 8)])

    def test_bad_body_is_400(self):
        for body in (None, {}, {"book_id": "1"}, {"book_id": True}, [1]):
            status, data = server.dispatch("POST", "/returns", body)
            self.assertEqual(status, 400, body)
            self.assertIn("error", data)

    def test_route_is_in_table(self):
        self.assertIn(("POST", "/returns", routes.return_book), routes.ROUTES)


if __name__ == "__main__":
    unittest.main()
