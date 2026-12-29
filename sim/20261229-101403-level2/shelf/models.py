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
    isbn: str = None


BOOKS = []
STORES.append(BOOKS)


def normalize_isbn(isbn):
    if isbn is None:
        return None
    isbn = "".join(str(isbn).split()).replace("-", "")
    if not isbn.isdigit() or len(isbn) not in config.ISBN_LENGTHS:
        raise ValueError("that is not an isbn")
    return isbn


def find_isbn(isbn):
    try:
        isbn = normalize_isbn(isbn)
    except ValueError:
        return None
    return next((b for b in BOOKS if b.isbn == isbn), None)


def add_book(title, author, isbn=None):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    isbn = normalize_isbn(isbn)
    if isbn is not None and find_isbn(isbn) is not None:
        raise ValueError("the isbn is taken")
    book = Book(len(BOOKS) + 1, title, author, isbn)
    BOOKS.append(book)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


@dataclass
class Member:
    id: int
    name: str
    owes: int = 0  # cents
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


DATE_ERROR = "on must be a date, YYYY-MM-DD"
_DATE_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def today():
    """Today's date."""
    return datetime.date.today()


def parse_date(text):
    """The date that text spells as YYYY-MM-DD. Raise ValueError otherwise."""
    if not isinstance(text, str) or not _DATE_TEXT.fullmatch(text):
        raise ValueError(DATE_ERROR)
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_ERROR) from None


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: datetime.date
    due: datetime.date
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def loans_of(member_id):
    """The loans of this member, in the order they were made."""
    return [l for l in LOANS if l.member_id == member_id]


def lend(book_id, member_id, lent=None):
    """Lend a book from day lent (today by default) and return the loan."""
    lent = today() if lent is None else lent
    due = lent + datetime.timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent, due)
    LOANS.append(loan)
    return loan


def renew(book_id):
    """Move the due day of the book's loan on by LOAN_DAYS and return the loan.

    Raise LookupError when the book is not out, ValueError when the loan has
    no renewals left.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    loan.due = loan.due + datetime.timedelta(days=config.LOAN_DAYS)
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans whose due day is earlier than on, the earliest due first."""
    late = [l for l in LOANS if l.due < on]
    return sorted(late, key=lambda l: l.due)


def give_back(book_id, on=None):
    """End the book's loan on day on (today by default) and return (loan, fine).

    The fine is FINE_PER_DAY for each day after the due day, at most MAX_FINE,
    and 0 when the book is not late. The member owes the fine.
    """
    on = today() if on is None else on
    loan = find_loan(book_id)
    LOANS.remove(loan)
    late_days = max((on - loan.due).days, 0)
    fine = min(late_days * config.FINE_PER_DAY, config.MAX_FINE)
    if fine:
        find_member(loan.member_id).owes += fine
    return loan, fine


def pay(member_id, amount):
    """Take amount cents off what the member owes and return the member.

    Raise LookupError when there is no such member, ValueError when the amount
    is not a whole number above 0 or is more than the member owes.
    """
    member = find_member(member_id)
    if member is None:
        raise LookupError("no such member")
    if not isinstance(amount, int) or isinstance(amount, bool) or amount < 1:
        raise ValueError("amount must be a whole number above 0")
    if amount > member.owes:
        raise ValueError("that is more than the member owes")
    member.owes -= amount
    return member


def fines():
    """The members who owe something, the most first, equal ones by id."""
    owing = [m for m in MEMBERS if m.owes > 0]
    return sorted(owing, key=lambda m: (-m.owes, m.id))
