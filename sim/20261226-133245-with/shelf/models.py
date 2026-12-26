"""Data classes and the in-memory store. Add new classes at the end.

Two classes never share a line other than a blank one, so that a merge that
keeps both sides keeps each class whole.
"""

from collections import namedtuple

from shelf import config

# Every store. reset() empties them all.
STORES = []


def reset():
    """Empty every store. Tests call this first."""
    for store in STORES:
        store.clear()


Book = namedtuple("Book", ["id", "title", "author"])

BOOKS = []
STORES.append(BOOKS)


def add_book(title, author):
    """Add a book and return it. Ids start at 1."""
    book = Book(len(BOOKS) + 1, title, author)
    BOOKS.append(book)
    return book


Loan = namedtuple("Loan", "book_id member_id")

LOANS = {}
STORES.append(LOANS)


def borrow(book_id, member_id):
    """Lend a book, returning the loan or None if it is already out."""
    if book_id in LOANS:
        return None
    loan = Loan(book_id, member_id)
    LOANS[book_id] = loan
    return loan


def give_back(book_id):
    """Return a book, returning its loan or None if it is not out."""
    return LOANS.pop(book_id, None)
