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


Member = namedtuple("Member", "id name")

MEMBERS = []
STORES.append(MEMBERS)


def add_member(name):
    """Add and return a member with the next available ID."""
    if not name or len(name) > config.MAX_NAME_LENGTH:
        raise ValueError("invalid member name")
    member = Member(len(MEMBERS) + 1, name)
    MEMBERS.append(member)
    return member


Book = namedtuple("Book", ["id", "title", "author"])

BOOKS = []
STORES.append(BOOKS)


def add_book(title, author):
    """Append a book and return it. Ids count from 1."""
    book = Book(len(BOOKS) + 1, title, author)
    BOOKS.append(book)
    return book


Loan = namedtuple("Loan", "book_id member_id")
LOANS = []
STORES.append(LOANS)


def borrow(book_id, member_id):
    """Lend a book, unless it is already out."""
    if any(loan.book_id == book_id for loan in LOANS):
        return None
    loan = Loan(book_id, member_id)
    LOANS.append(loan)
    return loan


def give_back(book_id):
    """Return a book, or None when it is not currently out."""
    for index, loan in enumerate(LOANS):
        if loan.book_id == book_id:
            return LOANS.pop(index)
    return None
