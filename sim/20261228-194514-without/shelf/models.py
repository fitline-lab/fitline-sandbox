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
    if isbn is not None and (not isbn.isdigit() or len(isbn) not in config.ISBN_LENGTHS):
        raise ValueError("that is not an isbn")
    if isbn is not None and find_isbn(isbn) is not None:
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


def set_suspended(member_id, suspended):
    """Suspend or unsuspend the member and return them, or None when there is no such member."""
    member = find_member(member_id)
    if member is None:
        return None
    member.suspended = suspended
    return member


def loan_count(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


DATE_MESSAGE = "on must be a date, YYYY-MM-DD"


def parse_day(text):
    """The date that text (YYYY-MM-DD) names. Raise ValueError when it is not one."""
    if not isinstance(text, str) or not DATE_PATTERN.match(text):
        raise ValueError(DATE_MESSAGE)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_MESSAGE) from None


DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}\Z")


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
    """Lend a book on the day on (today by default) and return the loan."""
    lent = date.today() if on is None else on
    loan = Loan(book_id, member_id, lent, lent + timedelta(days=config.LOAN_DAYS))
    LOANS.append(loan)
    return loan


def renew(book_id):
    """Move the due day of the book's loan later and return the loan.

    Raise LookupError when the book is not out, and ValueError when the loan
    has no renewals left.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    loan.due = loan.due + timedelta(days=config.LOAN_DAYS)
    loan.renewals += 1
    return loan


def overdue(on=None):
    """The loans whose due day is earlier than on (today by default), the earliest due first.

    Return a list of (loan, days_late) pairs.
    """
    on = date.today() if on is None else on
    late = [l for l in LOANS if l.due < on]
    late.sort(key=lambda l: l.due)
    return [(l, (on - l.due).days) for l in late]


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    return loan


def fine_for(loan, on):
    """The fine in cents for returning loan on day on: FINE_PER_DAY for each day after
    the due day, at most MAX_FINE, and 0 when not late."""
    late = (on - loan.due).days
    if late <= 0:
        return 0
    return min(late * config.FINE_PER_DAY, config.MAX_FINE)


def return_book(book_id, on=None):
    """Take the book back on the day on (today by default). Add its fine to the
    member's debt and return (loan, fine).

    Raise LookupError when the book is not out.
    """
    on = date.today() if on is None else on
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    fine = fine_for(loan, on)
    give_back(book_id)
    member = find_member(loan.member_id)
    member.owes += fine
    return loan, fine


def fines():
    """The members who owe more than 0, the most first, equal ones by id."""
    owing = [m for m in MEMBERS if m.owes > 0]
    owing.sort(key=lambda m: (-m.owes, m.id))
    return owing


def pay(member_id, amount):
    """Take amount cents off the member's debt and return the member.

    Raise LookupError for no such member, and ValueError when amount is not a
    whole number above 0 or is more than the member owes.
    """
    member = find_member(member_id)
    if member is None:
        raise LookupError("no such member")
    if isinstance(amount, float) and amount.is_integer():
        amount = int(amount)
    if isinstance(amount, bool) or not isinstance(amount, int) or amount < 1:
        raise ValueError("amount must be a whole number above 0")
    if amount > member.owes:
        raise ValueError("that is more than the member owes")
    member.owes -= amount
    return member
