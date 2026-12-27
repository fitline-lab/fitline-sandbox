"""Data classes and the in-memory stores."""

from dataclasses import dataclass

from shelf import config

# Every store. reset() empties them all.
STORES = []
_next_log_number = 1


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
    reference: bool = False


BOOKS = []
STORES.append(BOOKS)

REFERENCE_BOOKS = []
STORES.append(REFERENCE_BOOKS)


def normalize_isbn(isbn):
    if isbn is None:
        return None
    isbn = isbn.replace("-", "").replace(" ", "")
    if not isbn.isdigit() or len(isbn) not in config.ISBN_LENGTHS:
        raise ValueError("that is not an isbn")
    return isbn


def add_book(title, author, isbn=None):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    isbn = normalize_isbn(isbn)
    if isbn is not None and any(b.isbn == isbn for b in BOOKS):
        raise ValueError("the isbn is taken")
    book = Book(len(BOOKS) + 1, title, author, isbn)
    BOOKS.append(book)
    _record_log("added book %d" % book.id)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def set_reference(book, reference):
    """Mark a book as reference-only, or make it lendable again."""
    if reference:
        if book not in REFERENCE_BOOKS:
            if len(REFERENCE_BOOKS) >= config.MAX_REFERENCE_BOOKS:
                raise ValueError("too many reference books")
            REFERENCE_BOOKS.append(book)
        book.reference = True
    else:
        if book in REFERENCE_BOOKS:
            REFERENCE_BOOKS.remove(book)
        book.reference = False
    return book


def find_book_by_isbn(isbn):
    try:
        isbn = normalize_isbn(isbn)
    except ValueError:
        return None
    return next((b for b in BOOKS if b.isbn == isbn), None)


@dataclass
class Member:
    id: int
    name: str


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
    _record_log("added member %d" % member.id)
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


@dataclass
class Loan:
    book_id: int
    member_id: int


LOANS = []
STORES.append(LOANS)


@dataclass
class LogEntry:
    number: int
    what: str


LOGS = []
STORES.append(LOGS)


def _record_log(what):
    """Keep a numbered log entry, trimming it to the configured size."""
    global _next_log_number
    LOGS.append(LogEntry(_next_log_number, what))
    _next_log_number += 1
    del LOGS[:-config.LOG_LIMIT]


def log_entries(kind=None):
    """Return log entries newest first, optionally limited to a kind."""
    entries = list(reversed(LOGS))
    if kind == "books":
        entries = [entry for entry in entries
                   if entry.what.startswith("added book ")]
    elif kind == "members":
        entries = [entry for entry in entries
                   if entry.what.startswith("added member ")]
    elif kind == "loans":
        entries = [entry for entry in entries
                   if entry.what.startswith("lent book ")
                   or entry.what.startswith("book ") and
                   entry.what.endswith(" came back")]
    return entries


def clear_log():
    """Empty the log and return the number of entries removed."""
    count = len(LOGS)
    LOGS.clear()
    return count


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def lend(book_id, member_id):
    """Lend a book and return the loan."""
    loan = Loan(book_id, member_id)
    LOANS.append(loan)
    _record_log("lent book %d to member %d" % (book_id, member_id))
    return loan


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    _record_log("book %d came back" % book_id)
    return loan
