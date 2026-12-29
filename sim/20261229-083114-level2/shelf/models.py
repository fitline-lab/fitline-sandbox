"""Data classes and the in-memory stores."""

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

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


def normalize_isbn(isbn):
    return str(isbn).replace("-", "").replace(" ", "")


def find_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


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


def suspend_member(member_id, suspended=True):
    """Suspend or unsuspend a member and return the member, or None if there is no such member."""
    member = find_member(member_id)
    if member is not None:
        member.suspended = bool(suspended)
    return member


DATE_MESSAGE = "on must be a date, YYYY-MM-DD"


class NotOut(Exception):
    """The book is not out, so it cannot be renewed."""


class NoRenewalsLeft(Exception):
    """The loan has been renewed MAX_RENEWALS times already."""


def parse_date(text):
    """Read a YYYY-MM-DD date. Raise ValueError when it is not one."""
    if not isinstance(text, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise ValueError(DATE_MESSAGE)
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(DATE_MESSAGE)


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: date
    due: date
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def count_loans(member_id):
    """How many books this member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id, on=None):
    """Lend a book on the day on (today by default) and return the loan."""
    lent = on or date.today()
    loan = Loan(book_id, member_id, lent, lent + timedelta(days=config.LOAN_DAYS))
    LOANS.append(loan)
    return loan


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan."""
    loan = find_loan(book_id)
    if loan is None:
        raise NotOut("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise NoRenewalsLeft("no renewals left")
    loan.due = loan.due + timedelta(days=config.LOAN_DAYS)
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans due before the day on, earliest due first, as (loan, days late) pairs."""
    late = [(l, (on - l.due).days) for l in LOANS if l.due < on]
    late.sort(key=lambda pair: pair[0].due)
    return late


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    return loan


@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def rate_book(book_id, stars):
    """Rate a book and return it. Raises ValueError for bad stars, LookupError for no such book."""
    if type(stars) is not int or not 1 <= stars <= config.MAX_STARS:
        raise ValueError("stars must be a number from 1 to %d" % config.MAX_STARS)
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    RATINGS.append(Rating(book_id, stars))
    return book


def rating_count(book_id):
    """How many ratings the book got."""
    return sum(1 for r in RATINGS if r.book_id == book_id)


def average_rating(book_id):
    """The average of the book's stars, rounded to one decimal (half up), or None without ratings."""
    stars = [r.stars for r in RATINGS if r.book_id == book_id]
    if not stars:
        return None
    average = Decimal(sum(stars)) / Decimal(len(stars))
    return float(average.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
