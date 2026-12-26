import unittest

from shelf import models


class LoanTests(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_borrow_and_give_back(self):
        loan = models.borrow(1, 2)
        self.assertEqual(loan, models.Loan(1, 2))
        self.assertIsNone(models.borrow(1, 3))
        self.assertEqual(models.give_back(1), loan)
        self.assertIsNone(models.give_back(1))


if __name__ == "__main__":
    unittest.main()
