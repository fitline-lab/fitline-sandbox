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


DATE_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_date(text):
    """The day that text (YYYY-MM-DD) names, or None when it is not a date."""
    if not isinstance(text, str) or not DATE_TEXT.fullmatch(text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def day_or_today(text):
    """The day that text names; today when text is None. None when text is not a date."""
    if text is None:
        return date.today()
    return parse_date(text)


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


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str  # the day lent, YYYY-MM-DD
    due: str  # the day it is due, YYYY-MM-DD
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def lend(book_id, member_id, lent):
    """Lend a book on the day lent (a date) and return the loan."""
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
    """Move the due day of the book's loan LOAN_DAYS later and return the loan.

    Raises LookupError when the book is not out, and ValueError when the
    loan has no renewals left.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    due = date.fromisoformat(loan.due) + timedelta(days=config.LOAN_DAYS)
    loan.due = due.isoformat()
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans due before the day on, earliest due first.

    Return a list of (loan, days_late) pairs.
    """
    late = []
    for loan in LOANS:
        days = (on - date.fromisoformat(loan.due)).days
        if days > 0:
            late.append((loan, days))
    late.sort(key=lambda pair: pair[0].due)
    return late
