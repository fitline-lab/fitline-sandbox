import unittest

from shelf import models, server


class TestBorrowBook(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_lend_answers_201_with_the_loan(self):
        status, data = server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 2})
        self.assertEqual(status, 201)
        self.assertEqual(data, {"book_id": 1, "member_id": 2})

    def test_lend_is_kept(self):
        server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 2})
        self.assertEqual(models.LOANS, [models.Loan(1, 2)])

    def test_book_already_out_is_409(self):
        server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 2})
        status, data = server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 3})
        self.assertEqual(status, 409)
        self.assertIn("error", data)
        self.assertEqual(models.LOANS, [models.Loan(1, 2)])

    def test_other_book_can_be_lent_to_same_member(self):
        server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 2})
        status, data = server.dispatch("POST", "/loans", {"book_id": 2, "member_id": 2})
        self.assertEqual(status, 201)
        self.assertEqual(data, {"book_id": 2, "member_id": 2})

    def test_missing_fields_is_400(self):
        for body in ({}, {"book_id": 1}, {"member_id": 2}):
            status, data = server.dispatch("POST", "/loans", body)
            self.assertEqual(status, 400, body)
            self.assertIn("error", data)
        self.assertEqual(models.LOANS, [])

    def test_non_number_fields_is_400(self):
        bodies = (
            {"book_id": "1", "member_id": 2},
            {"book_id": 1, "member_id": None},
            {"book_id": True, "member_id": 2},
            {"book_id": 1.5, "member_id": 2},
        )
        for body in bodies:
            status, data = server.dispatch("POST", "/loans", body)
            self.assertEqual(status, 400, body)
            self.assertIn("error", data)
        self.assertEqual(models.LOANS, [])

    def test_body_not_an_object_is_400(self):
        for body in (None, [1, 2], "x"):
            status, data = server.dispatch("POST", "/loans", body)
            self.assertEqual(status, 400, body)
            self.assertIn("error", data)
        self.assertEqual(models.LOANS, [])


if __name__ == "__main__":
    unittest.main()
