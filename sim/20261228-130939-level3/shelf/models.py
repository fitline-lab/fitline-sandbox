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
    reference: bool = False
    isbn: str | None = None


BOOKS = []
STORES.append(BOOKS)


def normalize_isbn(isbn):
    if isbn is None:
        return None
    return isbn.replace("-", "").replace(" ", "")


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
        if any(book.isbn == isbn for book in BOOKS):
            raise ValueError("the isbn is taken")
    book = Book(len(BOOKS) + 1, title, author, isbn=isbn)
    BOOKS.append(book)
    return book


def set_reference(book_id, reference=True):
    """Mark a book as reference-only, or make it lendable again."""
    book = find_book(book_id)
    if book is None:
        raise ValueError("no such book")
    if reference and find_loan(book_id) is not None:
        raise ValueError("the book is out")
    if reference and not book.reference:
        if sum(b.reference for b in BOOKS) >= config.MAX_REFERENCE_BOOKS:
            raise ValueError("too many reference books")
    book.reference = reference
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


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


NOT_A_DATE = "on must be a date, YYYY-MM-DD"
_DATE_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_date(text):
    """The day that YYYY-MM-DD text names. Raise ValueError when it is not one."""
    if not isinstance(text, str) or not _DATE_TEXT.fullmatch(text):
        raise ValueError(NOT_A_DATE)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(NOT_A_DATE) from None


def set_suspended(member, suspended):
    """Suspend the member, or end the suspension, and return the member."""
    member.suspended = suspended
    return member


def count_loans(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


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


def lend(book_id, member_id, on=None):
    """Lend a book on the day `on` (today by default) and return the loan."""
    lent = date.today() if on is None else on
    loan = Loan(book_id, member_id, lent, lent + timedelta(days=config.LOAN_DAYS))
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
    loan.due += timedelta(days=config.LOAN_DAYS)
    loan.renewals += 1
    return loan


def overdue(on=None):
    """The loans whose due day is earlier than `on` (today by default), the
    earliest due first, as (loan, days late) pairs."""
    on = date.today() if on is None else on
    late = sorted((l for l in LOANS if l.due < on), key=lambda l: l.due)
    return [(loan, (on - loan.due).days) for loan in late]


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    return loan


@dataclass
class Hold:
    book_id: int
    member_id: int


HOLDS = []
STORES.append(HOLDS)


def holds_for(book_id):
    """The queue of holds on this book, the oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def find_hold(book_id, member_id):
    """The member's hold on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def count_holds(member_id):
    """How many holds the member has now, on any book."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def add_hold(book_id, member_id):
    """Put the member in the queue for the book and return the hold."""
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold


def remove_hold(hold):
    """Take a hold out of the queue and return it."""
    HOLDS.remove(hold)
    return hold
