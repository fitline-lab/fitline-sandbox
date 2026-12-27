"""Data classes and the in-memory stores."""

import re
from dataclasses import dataclass
from datetime import date, timedelta

from shelf import config

# Every store. reset() empties them all.
STORES = []

DATE_ERROR = "on must be a date, YYYY-MM-DD"


def reset():
    """Empty every store. Tests call this first."""
    for store in STORES:
        store.clear()


def parse_date(text):
    """The date that text spells as YYYY-MM-DD. Raise ValueError when it is not one."""
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        raise ValueError(DATE_ERROR)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_ERROR) from None


def today_text():
    """Today as YYYY-MM-DD."""
    return date.today().isoformat()


def add_days(text, days):
    """The day days after the date text, as YYYY-MM-DD."""
    return (parse_date(text) + timedelta(days=days)).isoformat()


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
        if find_isbn(isbn) is not None:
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


def set_suspended(member_id, suspended):
    """Suspend or unsuspend a member and return the member, or None if there is none."""
    member = find_member(member_id)
    if member is not None:
        member.suspended = bool(suspended)
    return member


def loan_count(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str  # YYYY-MM-DD
    due: str  # YYYY-MM-DD
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def lend(book_id, member_id, on=None):
    """Lend a book on the day on (today when None; checked by the caller) and return the loan."""
    lent = today_text() if on is None else parse_date(on).isoformat()
    loan = Loan(book_id, member_id, lent, add_days(lent, config.LOAN_DAYS))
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
    loan.due = add_days(loan.due, config.LOAN_DAYS)
    loan.renewals += 1
    return loan


def overdue_loans(on):
    """The loans whose due day is earlier than on (YYYY-MM-DD), the earliest due first."""
    late = [l for l in LOANS if l.due < on]
    return sorted(late, key=lambda l: l.due)


def days_late(loan, on):
    """How many days after its due day the loan is on the day on."""
    return (parse_date(on) - parse_date(loan.due)).days


@dataclass
class Hold:
    book_id: int
    member_id: int


# The holds are kept in the order they were made, so a book's queue is the
# holds of that book in list order: the oldest first.
HOLDS = []
STORES.append(HOLDS)


def holds_for(book_id):
    """The holds of this book, the oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def holds_of(member_id):
    """The holds the member has now."""
    return [h for h in HOLDS if h.member_id == member_id]


def find_hold(book_id, member_id):
    """The hold of this member on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def hold_position(book_id, member_id):
    """The place of the member in the queue of the book (1 is next), or None."""
    for index, hold in enumerate(holds_for(book_id)):
        if hold.member_id == member_id:
            return index + 1
    return None


def hold_error(book_id, member_id):
    """Why the member cannot hold the book, as (status, message); None when they can."""
    if find_book(book_id) is None:
        return 404, "no such book"
    if find_member(member_id) is None:
        return 404, "no such member"
    loan = find_loan(book_id)
    if loan is None and not holds_for(book_id):
        return 409, "the book is available"
    if loan is not None and loan.member_id == member_id:
        return 409, "the member has the book"
    if find_hold(book_id, member_id) is not None:
        return 409, "already on hold"
    if find_member(member_id).suspended:
        return 409, "the member is suspended"
    if len(holds_of(member_id)) >= config.MAX_HOLDS:
        return 409, "the member has too many holds"
    return None


def add_hold(book_id, member_id):
    """Put the member at the back of the book's queue and return the position. Checked by the caller."""
    HOLDS.append(Hold(book_id, member_id))
    return hold_position(book_id, member_id)


def cancel_hold(book_id, member_id):
    """Remove the member's hold on the book and return it, or None when there is none."""
    hold = find_hold(book_id, member_id)
    if hold is not None:
        HOLDS.remove(hold)
    return hold
