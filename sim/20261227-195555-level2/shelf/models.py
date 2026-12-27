"""Data classes and the in-memory stores."""

import datetime
import re
from dataclasses import dataclass

from shelf import config

# Every store. reset() empties them all.
STORES = []


def reset():
    """Empty every store. Tests call this first."""
    for store in STORES:
        store.clear()


@dataclass
class Book:
    id: int
    title: str
    author: str
    reference: bool = False
    isbn: str = None


BOOKS = []
STORES.append(BOOKS)

REFERENCE_BOOKS = []
STORES.append(REFERENCE_BOOKS)


def normalize_isbn(isbn):
    if isbn is None:
        return None
    return str(isbn).replace("-", "").replace(" ", "")


def add_book(title, author, isbn=None):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    isbn = normalize_isbn(isbn)
    if isbn is not None and (not isbn.isdigit() or len(isbn) not in config.ISBN_LENGTHS):
        raise ValueError("that is not an isbn")
    if isbn is not None and find_isbn(isbn) is not None:
        raise ValueError("the isbn is taken")
    book = Book(len(BOOKS) + 1, title, author, isbn=isbn)
    BOOKS.append(book)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def set_reference(book_id, reference=True):
    """Make a book reference-only, or make it lendable again."""
    if book_id is None:
        raise ValueError("id is needed")
    book = find_book(book_id)
    if book is None:
        raise ValueError("no such book")
    if reference:
        if find_loan(book_id) is not None:
            raise ValueError("the book is out")
        if not book.reference and len(REFERENCE_BOOKS) >= config.MAX_REFERENCE_BOOKS:
            raise ValueError("too many reference books")
        if not book.reference:
            REFERENCE_BOOKS.append(book)
        book.reference = True
    else:
        if book.reference:
            REFERENCE_BOOKS.remove(book)
        book.reference = False
    return book

def find_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


@dataclass
class Member:
    id: int
    name: str


MEMBERS = []
STORES.append(MEMBERS)


def add_member(name):
    """Add a member and return it."""
    if not name:
        raise ValueError("name is needed")
    if len(name) > config.MAX_NAME_LENGTH:
        raise ValueError("the name is too long")
    member = Member(len(MEMBERS) + 1, name)
    MEMBERS.append(member)
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


DATE_ERROR = "on must be a date, YYYY-MM-DD"
_DATE_SHAPE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_date(text):
    """The date for text YYYY-MM-DD. Raise ValueError when it is not one."""
    if not isinstance(text, str) or not _DATE_SHAPE.fullmatch(text):
        raise ValueError(DATE_ERROR)
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_ERROR) from None


def today():
    """Today's date."""
    return datetime.date.today()


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str = ""
    due: str = ""
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def lend(book_id, member_id, lent=None):
    """Lend a book on the date lent (today when None) and return the loan."""
    lent = lent or today()
    due = lent + datetime.timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent.isoformat(), due.isoformat(), 0)
    LOANS.append(loan)
    return loan


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    return loan


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan.

    Raise LookupError when the book is not out, and ValueError when the loan
    has no renewals left.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    due = parse_date(loan.due) + datetime.timedelta(days=config.LOAN_DAYS)
    loan.due = due.isoformat()
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans whose due day is earlier than on, earliest due first.

    Return a list of (loan, days_late) pairs.
    """
    late = []
    for loan in LOANS:
        days = (on - parse_date(loan.due)).days
        if days > 0:
            late.append((loan, days))
    late.sort(key=lambda pair: parse_date(pair[0].due))
    return late
