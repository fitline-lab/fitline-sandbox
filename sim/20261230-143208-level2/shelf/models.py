"""Data classes and the in-memory stores."""

from dataclasses import dataclass

from shelf import config

# Every store. reset() empties them all.
STORES = []


def reset():
    """Empty every store and restart the log numbers. Tests call this first."""
    global _last_log_number
    for store in STORES:
        store.clear()
    _last_log_number = 0


# The log: what happened, numbered from 1. Only the newest config.LOG_LIMIT entries are kept.
@dataclass
class LogEntry:
    number: int
    kind: str  # "books", "members" or "loans"
    what: str


LOG = []
STORES.append(LOG)
LOG_KINDS = ("books", "members", "loans")
_last_log_number = 0


def record(kind, what):
    """Add an entry to the log, and drop the oldest ones past config.LOG_LIMIT."""
    global _last_log_number
    _last_log_number += 1
    LOG.append(LogEntry(_last_log_number, kind, what))
    del LOG[:max(0, len(LOG) - config.LOG_LIMIT)]


def log_entries(kind=None):
    """The log entries, newest first; only of this kind when kind is given.

    Raise ValueError for a kind that is not books, members or loans.
    """
    if kind is not None and kind not in LOG_KINDS:
        raise ValueError("kind must be books, members or loans")
    entries = [e for e in LOG if kind is None or e.kind == kind]
    return list(reversed(entries))


def clear_log():
    """Empty the log and return how many entries it had. Numbers go on."""
    count = len(LOG)
    LOG.clear()
    return count


@dataclass
class Book:
    id: int
    title: str
    author: str
    isbn: str | None = None


BOOKS = []
STORES.append(BOOKS)


def normalize_isbn(isbn):
    if not isinstance(isbn, str):
        raise ValueError("that is not an isbn")
    normalized = isbn.replace("-", "").replace(" ", "")
    if not normalized.isdigit() or len(normalized) not in config.ISBN_LENGTHS:
        raise ValueError("that is not an isbn")
    return normalized


def add_book(title, author, isbn=None):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if any(book.isbn == isbn for book in BOOKS):
            raise ValueError("the isbn is taken")
    book = Book(len(BOOKS) + 1, title, author, isbn)
    BOOKS.append(book)
    record("books", "added book %d" % book.id)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def find_books(text=None, sort=None, available=None):
    """The books that fit the search, in order.

    text: only books whose title or author contains it, ignoring case.
    sort: "title" or "author", ignoring case, equal ones by id; None keeps id order.
    available: True for the books that are not lent, False for the lent ones.
    Raise ValueError for a bad sort.
    """
    if sort not in (None, "title", "author"):
        raise ValueError("sort must be title or author")
    books = list(BOOKS)
    if text is not None:
        needle = text.lower()
        books = [b for b in books if needle in b.title.lower() or needle in b.author.lower()]
    if available is not None:
        books = [b for b in books if (find_loan(b.id) is None) == available]
    if sort is not None:
        books.sort(key=lambda b: (getattr(b, sort).lower(), b.id))
    return books


def authors():
    """The authors with their number of books, as (author, count), by name ignoring case.

    Authors are told apart ignoring case; the name shown is the one of the lowest-id book.
    """
    found = {}
    for book in BOOKS:
        entry = found.setdefault(book.author.lower(), [book.author, 0])
        entry[1] += 1
    return sorted(((name, count) for name, count in found.values()), key=lambda row: row[0].lower())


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
    record("members", "added member %d" % member.id)
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


def suspend(member_id, flag=True):
    """Set a member's suspension and return the member, or None when there is no such member."""
    member = find_member(member_id)
    if member is not None:
        member.suspended = flag
    return member


@dataclass
class Loan:
    book_id: int
    member_id: int


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def loan_count(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id):
    """Lend a book and return the loan."""
    loan = Loan(book_id, member_id)
    LOANS.append(loan)
    record("loans", "lent book %d to member %d" % (book_id, member_id))
    return loan


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    record("loans", "book %d came back" % book_id)
    LOANS.remove(loan)
    return loan
