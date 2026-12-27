"""Data classes and the in-memory stores."""

from dataclasses import dataclass

from shelf import config

# Every store. reset() empties them all.
STORES = []
_next_log_number = 1


def reset():
    """Empty every store. Tests call this first."""
    global _next_log_number
    for store in STORES:
        store.clear()
    _next_log_number = 1


@dataclass
class Book:
    id: int
    title: str
    author: str
    reference: bool = False
    isbn: str = None


BOOKS = []
STORES.append(BOOKS)

REFERENCE_BOOKS = []
STORES.append(REFERENCE_BOOKS)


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
    book = Book(len(BOOKS) + 1, title, author, isbn=isbn)
    BOOKS.append(book)
    add_log("added book %d" % book.id)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def set_reference(book_id, reference=True):
    """Make a book reference-only, or make it lendable again."""
    if book_id is None:
        raise ValueError("id is needed")
    book = find_book(book_id)
    if book is None:
        raise ValueError("no such book")
    if reference:
        if find_loan(book_id) is not None:
            raise ValueError("the book is out")
        if not book.reference and len(REFERENCE_BOOKS) >= config.MAX_REFERENCE_BOOKS:
            raise ValueError("too many reference books")
        if not book.reference:
            REFERENCE_BOOKS.append(book)
        book.reference = True
    else:
        if book.reference:
            REFERENCE_BOOKS.remove(book)
        book.reference = False
    return book

def find_isbn(isbn):
    isbn = normalize_isbn(isbn)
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
    add_log("added member %d" % member.id)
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


def add_log(what):
    """Record an event, retaining only the configured newest entries."""
    global _next_log_number
    LOGS.append(LogEntry(_next_log_number, what))
    _next_log_number += 1
    del LOGS[:-config.LOG_LIMIT]


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def lend(book_id, member_id):
    """Lend a book and return the loan."""
    loan = Loan(book_id, member_id)
    LOANS.append(loan)
    add_log("lent book %d to member %d" % (book_id, member_id))
    return loan


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    add_log("book %d came back" % book_id)
    return loan
