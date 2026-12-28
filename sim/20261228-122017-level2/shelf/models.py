"""Data classes and the in-memory stores."""

from dataclasses import dataclass

import datetime
import re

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
    isbn: str | None = None


BOOKS = []
STORES.append(BOOKS)


def add_book(title, author, isbn=None):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if len(isbn) not in config.ISBN_LENGTHS:
            raise ValueError("that is not an isbn")
        if any(book.isbn == isbn for book in BOOKS):
            raise ValueError("the isbn is taken")
    book = Book(len(BOOKS) + 1, title, author, isbn)
    BOOKS.append(book)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def normalize_isbn(isbn):
    return "".join(str(isbn).split()).replace("-", "")


def find_book_by_isbn(isbn):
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


DATE_MESSAGE = "on must be a date, YYYY-MM-DD"
DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_date(text):
    """The day that text (YYYY-MM-DD) names. Raise ValueError if it names none."""
    if not isinstance(text, str) or not DATE_PATTERN.fullmatch(text):
        raise ValueError(DATE_MESSAGE)
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_MESSAGE)


def today():
    """Today's day as YYYY-MM-DD text."""
    return datetime.date.today().isoformat()


def set_suspended(member, suspended):
    """Suspend the member, or end the suspension, and return the member."""
    member.suspended = suspended
    return member


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str
    due: str
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def loan_count(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id):
    """Lend a book today and return the loan."""
    loan = Loan(book_id, member_id, "", "")
    set_lent(loan, today())
    LOANS.append(loan)
    return loan


def set_lent(loan, on):
    """Set the day a loan was lent (YYYY-MM-DD) and so its due day. Return the loan."""
    lent_day = parse_date(on)
    loan.lent = lent_day.isoformat()
    loan.due = (lent_day + datetime.timedelta(days=config.LOAN_DAYS)).isoformat()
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
    due_day = parse_date(loan.due) + datetime.timedelta(days=config.LOAN_DAYS)
    loan.due = due_day.isoformat()
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans whose due day is before the day `on` (a date), earliest due first.

    Return a list of (loan, days_late) pairs.
    """
    late = []
    for loan in LOANS:
        due_day = parse_date(loan.due)
        if due_day < on:
            late.append((due_day, loan, (on - due_day).days))
    late.sort(key=lambda item: item[0])
    return [(loan, days) for _, loan, days in late]
