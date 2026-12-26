import unittest

from shelf import models, server


class TestPostLoans(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_lending_a_book_is_201_with_the_loan(self):
        status, data = server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 2})
        self.assertEqual(status, 201)
        self.assertEqual(data, {"book_id": 1, "member_id": 2})
        self.assertEqual(models.LOANS, [models.Loan(1, 2)])

    def test_book_already_out_is_409(self):
        server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 2})
        status, data = server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 3})
        self.assertEqual(status, 409)
        self.assertIn("error", data)
        self.assertEqual(models.LOANS, [models.Loan(1, 2)])

    def test_other_books_can_be_lent_to_the_same_member(self):
        server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 2})
        status, data = server.dispatch("POST", "/loans", {"book_id": 3, "member_id": 2})
        self.assertEqual(status, 201)
        self.assertEqual(data, {"book_id": 3, "member_id": 2})

    def test_missing_fields_are_400(self):
        for body in ({}, {"book_id": 1}, {"member_id": 2}, None):
            status, data = server.dispatch("POST", "/loans", body)
            self.assertEqual(status, 400, body)
            self.assertIn("error", data)
        self.assertEqual(models.LOANS, [])


if __name__ == "__main__":
    unittest.main()
