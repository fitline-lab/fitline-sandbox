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
    """Lend a book from day lent (today by default) and return the loan.

    The member's hold on the book, if any, ends.
    """
    lent = today() if lent is None else lent
    due = lent + datetime.timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent, due)
    LOANS.append(loan)
    HOLDS[:] = [h for h in HOLDS if not (h.book_id == book_id and h.member_id == member_id)]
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


def holds_of(book_id):
    """The queue of holds on this book, the oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def holds_by(member_id):
    """The holds of this member, in the order they were made."""
    return [h for h in HOLDS if h.member_id == member_id]


def hold_position(book_id, member_id):
    """The place of this member in the book's queue (1 is next), or None."""
    for index, hold in enumerate(holds_of(book_id), start=1):
        if hold.member_id == member_id:
            return index
    return None


def place_hold(book_id, member_id):
    """Put a member in the queue for a book and return the hold.

    Raise LookupError for an unknown book or member, ValueError when the hold
    is refused. The messages are the ones POST /holds answers with.
    """
    if find_book(book_id) is None:
        raise LookupError("no such book")
    member = find_member(member_id)
    if member is None:
        raise LookupError("no such member")
    loan = find_loan(book_id)
    queue = holds_of(book_id)
    if loan is None and not queue:
        raise ValueError("the book is available")
    if loan is not None and loan.member_id == member_id:
        raise ValueError("the member has the book")
    if hold_position(book_id, member_id) is not None:
        raise ValueError("already on hold")
    if member.suspended:
        raise ValueError("the member is suspended")
    if len(holds_by(member_id)) >= config.MAX_HOLDS:
        raise ValueError("the member has too many holds")
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold


def cancel_hold(book_id, member_id):
    """Remove a member's hold on a book and return it. Raise LookupError if none."""
    hold = next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)
    if hold is None:
        raise LookupError("no such hold")
    HOLDS.remove(hold)
    return hold


def next_holder(book_id):
    """The member id first in the book's queue, or None."""
    queue = holds_of(book_id)
    return queue[0].member_id if queue else None
