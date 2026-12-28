"""Data classes and the in-memory stores."""

import re
from dataclasses import dataclass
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


DATE_ERROR = "on must be a date, YYYY-MM-DD"


def parse_date(text):
    """The date for text YYYY-MM-DD. Raise ValueError when it is not one."""
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        raise ValueError(DATE_ERROR)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_ERROR) from None


def on_day(text):
    """The day given as text YYYY-MM-DD, or today when text is None."""
    if text is None:
        return date.today()
    return parse_date(text)


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: date
    due: date
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


class NotOut(ValueError):
    """The book is not out, so it has no loan to renew."""


class NoRenewals(ValueError):
    """The loan has been renewed as many times as allowed."""


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def lend(book_id, member_id, lent=None):
    """Lend a book from day lent (today by default) and return the loan."""
    if lent is None:
        lent = date.today()
    due = lent + timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent, due)
    LOANS.append(loan)
    return loan


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    return loan


def renew(book_id):
    """Move the due day of the book's loan later and return the loan."""
    loan = find_loan(book_id)
    if loan is None:
        raise NotOut("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise NoRenewals("no renewals left")
    loan.due += timedelta(days=config.LOAN_DAYS)
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans whose due day is earlier than on, the earliest due first."""
    late = [l for l in LOANS if l.due < on]
    return sorted(late, key=lambda l: l.due)


def days_late(loan, on):
    """How many days the loan is past its due day on day on."""
    return (on - loan.due).days
