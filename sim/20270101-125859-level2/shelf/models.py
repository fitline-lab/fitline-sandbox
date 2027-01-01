"""Data classes and the in-memory stores."""

from dataclasses import dataclass
import re

from datetime import date, timedelta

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


BOOKS = []
STORES.append(BOOKS)


def add_book(title, author):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    book = Book(len(BOOKS) + 1, title, author)
    BOOKS.append(book)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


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


DATE_MESSAGE = "on must be a date, YYYY-MM-DD"
_DATE_SHAPE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_date(text):
    """The date that text (YYYY-MM-DD) names. Raise ValueError when it names none."""
    if not isinstance(text, str) or not _DATE_SHAPE.fullmatch(text):
        raise ValueError(DATE_MESSAGE)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_MESSAGE)


class NotOut(ValueError):
    """The book is not out, so it cannot be renewed."""


class NoRenewals(ValueError):
    """The loan has used up its renewals."""


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str = ""     # the day the book was lent, YYYY-MM-DD
    due: str = ""      # the day it is due back, YYYY-MM-DD
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def lend(book_id, member_id, lent=None):
    """Lend a book and return the loan. lent is a date; today by default."""
    lent = lent or date.today()
    due = lent + timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent.isoformat(), due.isoformat())
    LOANS.append(loan)
    return loan


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    return loan


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan."""
    loan = find_loan(book_id)
    if loan is None:
        raise NotOut("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise NoRenewals("no renewals left")
    loan.due = (parse_date(loan.due) + timedelta(days=config.LOAN_DAYS)).isoformat()
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans whose due day is earlier than the date on, earliest due first."""
    late = [l for l in LOANS if parse_date(l.due) < on]
    return sorted(late, key=lambda l: parse_date(l.due))


def days_late(loan, on):
    """How many days the loan is past its due day on the date on."""
    return (on - parse_date(loan.due)).days
