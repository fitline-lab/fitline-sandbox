"""Data classes and the in-memory stores."""

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from shelf import config

# Every store. reset() empties them all.
STORES = []

DATE_ERROR = "on must be a date, YYYY-MM-DD"
_DATE_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def reset():
    """Empty every store. Tests call this first."""
    for store in STORES:
        store.clear()


def today():
    """Today's date."""
    return date.today()


def parse_date(text):
    """The date that text (YYYY-MM-DD) names. Raise ValueError when it names none."""
    if not isinstance(text, str) or not _DATE_TEXT.fullmatch(text):
        raise ValueError(DATE_ERROR)
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(DATE_ERROR) from None


@dataclass
class Book:
    id: int
    title: str
    author: str
    isbn: str | None = None


BOOKS = []
STORES.append(BOOKS)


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
    if isbn is not None:
        if not isbn.isdigit() or len(isbn) not in config.ISBN_LENGTHS:
            raise ValueError("that is not an isbn")
        if find_isbn(isbn) is not None:
            raise ValueError("the isbn is taken")
    book = Book(len(BOOKS) + 1, title, author, isbn)
    BOOKS.append(book)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def find_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


@dataclass
class Member:
    id: int
    name: str
    suspended: bool = False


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


def set_suspended(member, suspended):
    """Suspend or unsuspend the member and return the member."""
    member.suspended = suspended
    return member


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str = ""  # the day lent, YYYY-MM-DD
    due: str = ""  # the day due, YYYY-MM-DD
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def count_loans(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id, on=None):
    """Lend a book and return the loan. on is the day lent (YYYY-MM-DD); today by default."""
    lent = parse_date(on) if on is not None else today()
    due = lent + timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent.isoformat(), due.isoformat(), 0)
    LOANS.append(loan)
    return loan


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan.

    Raise LookupError when the book is not out, ValueError when no renewals are left.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    due = parse_date(loan.due) + timedelta(days=config.LOAN_DAYS)
    loan.due = due.isoformat()
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans whose due day is earlier than on, earliest due first.

    Return a list of (loan, days late) pairs.
    """
    late = []
    for loan in LOANS:
        due = parse_date(loan.due)
        if due < on:
            late.append((loan, (on - due).days))
    late.sort(key=lambda pair: pair[0].due)
    return late


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    return loan
