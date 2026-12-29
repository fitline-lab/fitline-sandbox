"""Data classes and the in-memory stores."""

import datetime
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
    return isbn.replace("-", "").replace(" ", "")


def add_book(title, author, isbn=None):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    isbn = normalize_isbn(isbn)
    if isbn is not None and (not isbn.isdigit() or len(isbn) not in config.ISBN_LENGTHS):
        raise ValueError("that is not an isbn")
    if isbn is not None and any(book.isbn == isbn for book in BOOKS):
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
    email: str = None
    suspended: bool = False


MEMBERS = []
STORES.append(MEMBERS)


def normalize_email(email):
    email = email.strip().lower()
    if (not email or email.count("@") != 1 or any(c.isspace() for c in email)
            or not all(email.split("@")) or len(email) > config.MAX_EMAIL_LENGTH):
        raise ValueError("that is not an email address")
    return email


def check_email(email, member=None):
    email = normalize_email(email)
    if any(m is not member and m.email == email for m in MEMBERS):
        raise ValueError("the email is taken")
    return email


def add_member(name, email=None):
    """Add a member and return it."""
    if not name:
        raise ValueError("name is needed")
    if len(name) > config.MAX_NAME_LENGTH:
        raise ValueError("the name is too long")
    if email is not None:
        email = check_email(email)
    member = Member(len(MEMBERS) + 1, name, email)
    MEMBERS.append(member)
    return member


def set_member_email(member, email):
    member.email = check_email(email, member)
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


DATE_FORMAT = "%Y-%m-%d"
DATE_MESSAGE = "on must be a date, YYYY-MM-DD"


def parse_date(text):
    """The date for text YYYY-MM-DD, as a datetime.date. ValueError otherwise."""
    if not isinstance(text, str) or len(text) != 10:
        raise ValueError(DATE_MESSAGE)
    try:
        return datetime.datetime.strptime(text, DATE_FORMAT).date()
    except ValueError:
        raise ValueError(DATE_MESSAGE) from None


def format_date(day):
    """The text YYYY-MM-DD for a datetime.date."""
    return day.strftime(DATE_FORMAT)


def today():
    """Today's date as a datetime.date."""
    return datetime.date.today()


def set_suspended(member_id, suspended=True):
    """Suspend or unsuspend a member. Return the member, or None when there is no such member."""
    member = find_member(member_id)
    if member is not None:
        member.suspended = bool(suspended)
    return member


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str = ""
    due: str = ""
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def loans_of(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id, on=None):
    """Lend a book and return the loan. on is the day lent (text); today by default.

    The text on must already be a valid date (see parse_date).
    """
    lent = parse_date(on) if on is not None else today()
    due = lent + datetime.timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, format_date(lent), format_date(due), 0)
    LOANS.append(loan)
    return loan


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan.

    LookupError when the book is not out; ValueError when no renewals are left.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    due = parse_date(loan.due) + datetime.timedelta(days=config.LOAN_DAYS)
    loan.due = format_date(due)
    loan.renewals += 1
    return loan


def overdue(on=None):
    """The loans whose due day is earlier than on (text; today by default), earliest due first.

    Each is returned as a (loan, days_late) pair.
    """
    day = parse_date(on) if on is not None else today()
    late = []
    for loan in LOANS:
        due = parse_date(loan.due)
        if due < day:
            late.append((loan, (day - due).days))
    late.sort(key=lambda pair: pair[0].due)
    return late


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    return loan


def is_out(book_id):
    """True when the book is lent to a member now."""
    return find_loan(book_id) is not None


def search_books(text=None, sort=None, available=None):
    """The books that match, in the order asked for.

    text: only books whose title or author contains it, ignoring case.
    sort: "title" or "author", ignoring case; equal ones by id. None keeps id order.
    available: "yes" for books not lent, "no" for books lent. None for all.
    Raise ValueError for a bad sort or available.
    """
    if sort not in (None, "title", "author"):
        raise ValueError("sort must be title or author")
    if available not in (None, "yes", "no"):
        raise ValueError("available must be yes or no")
    books = sorted(BOOKS, key=lambda b: b.id)
    if text is not None:
        needle = text.lower()
        books = [b for b in books
                 if needle in b.title.lower() or needle in b.author.lower()]
    if available is not None:
        books = [b for b in books if (not is_out(b.id)) == (available == "yes")]
    if sort is not None:
        books.sort(key=lambda b: (getattr(b, sort).lower(), b.id))
    return books


def author_counts():
    """[(author, number of books)], one per author, by name ignoring case.

    The name is spelled as the first book by that author spells it.
    """
    names, counts = {}, {}
    for book in sorted(BOOKS, key=lambda b: b.id):
        key = book.author.lower()
        names.setdefault(key, book.author)
        counts[key] = counts.get(key, 0) + 1
    return [(names[key], counts[key]) for key in sorted(counts)]
