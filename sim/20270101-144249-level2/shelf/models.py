"""Data classes and the in-memory stores."""

from dataclasses import dataclass
from datetime import date, timedelta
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
    isbn: str = None
    reference: bool = False


BOOKS = []
STORES.append(BOOKS)


def normalize_isbn(isbn):
    if not isinstance(isbn, str):
        return None
    value = re.sub(r"[-\s]", "", isbn)
    if not value.isdigit() or len(value) not in config.ISBN_LENGTHS:
        return None
    return value


def add_book(title, author, isbn=None):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if isbn is None:
            raise ValueError("that is not an isbn")
        if any(book.isbn == isbn for book in BOOKS):
            raise ValueError("the isbn is taken")
    book = Book(len(BOOKS) + 1, title, author, isbn)
    BOOKS.append(book)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def find_book_by_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


def set_reference(book, reference=True):
    """Mark a book as reference-only, or make it lendable again."""
    if reference and not book.reference:
        if sum(b.reference for b in BOOKS) >= config.MAX_REFERENCE_BOOKS:
            raise ValueError("too many reference books")
        book.reference = True
    else:
        book.reference = bool(reference)
    return book


@dataclass
class Member:
    id: int
    name: str
    email: str = None
    suspended: bool = False


MEMBERS = []
STORES.append(MEMBERS)


def normalize_email(email):
    if not isinstance(email, str):
        raise ValueError("that is not an email address")
    email = email.strip().lower()
    if (len(email) > config.MAX_EMAIL_LENGTH or email.count("@") != 1 or
            any(char.isspace() for char in email) or
            not all(email.split("@"))):
        raise ValueError("that is not an email address")
    return email


def find_member_by_email(email):
    email = email.strip().lower()
    return next((member for member in MEMBERS if member.email == email), None)


def add_member(name, email=None):
    """Add a member and return it."""
    if not name:
        raise ValueError("name is needed")
    if len(name) > config.MAX_NAME_LENGTH:
        raise ValueError("the name is too long")
    if email is not None:
        email = normalize_email(email)
        if find_member_by_email(email):
            raise ValueError("the email is taken")
    member = Member(len(MEMBERS) + 1, name, email)
    MEMBERS.append(member)
    return member


def set_member_email(member, email):
    email = normalize_email(email)
    existing = find_member_by_email(email)
    if existing is not None and existing is not member:
        raise ValueError("the email is taken")
    member.email = email
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


def set_suspended(member_id, suspended=True):
    """Suspend or unsuspend a member and return them."""
    member = find_member(member_id)
    if member is not None:
        member.suspended = bool(suspended)
    return member


def count_loans(member_id):
    """How many books the member has out now."""
    return sum(1 for loan in LOANS if loan.member_id == member_id)


DATE_ON_ERROR = "on must be a date, YYYY-MM-DD"
_DAY_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_day(text):
    if not isinstance(text, str) or not _DAY_TEXT.fullmatch(text):
        raise ValueError(DATE_ON_ERROR)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_ON_ERROR)


def today_text():
    return date.today().isoformat()


class NotOut(Exception):
    pass


class NoRenewalsLeft(Exception):
    pass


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


def lend(book_id, member_id, on=None):
    """Lend a book, on the given day or today, and return the loan."""
    lent = on or today_text()
    due = parse_day(lent) + timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent, due.isoformat())
    LOANS.append(loan)
    return loan


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    return loan


def renew(book_id):
    loan = find_loan(book_id)
    if loan is None:
        raise NotOut()
    if loan.renewals >= config.MAX_RENEWALS:
        raise NoRenewalsLeft()
    loan.due = (parse_day(loan.due) + timedelta(days=config.LOAN_DAYS)).isoformat()
    loan.renewals += 1
    return loan


def overdue(on):
    late = [loan for loan in LOANS if parse_day(loan.due) < on]
    return sorted(late, key=lambda loan: loan.due)
