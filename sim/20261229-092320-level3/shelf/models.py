"""Data classes and the in-memory stores."""

from dataclasses import dataclass

from shelf import config

# Every store. reset() empties them all.
STORES = []

# The number of the last log entry written. reset() starts again from 0.
_last_entry_number = 0


def reset():
    """Empty every store. Tests call this first."""
    global _last_entry_number
    for store in STORES:
        store.clear()
    _last_entry_number = 0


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
    record("books", "added book %d" % book.id)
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
    record("members", "added member %d" % member.id)
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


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


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def loans_of(member_id):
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
    LOANS.remove(loan)
    record("loans", "book %d came back" % book_id)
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


@dataclass
class Entry:
    number: int
    kind: str  # "books", "members" or "loans"
    what: str


LOG = []
STORES.append(LOG)
LOG_KINDS = ("books", "members", "loans")


def record(kind, what):
    """Write an entry to the log. Keep only the newest config.LOG_LIMIT entries."""
    global _last_entry_number
    _last_entry_number += 1
    LOG.append(Entry(_last_entry_number, kind, what))
    excess = len(LOG) - config.LOG_LIMIT
    if excess > 0:
        del LOG[:excess]


def log_entries(kind=None):
    """The log entries, newest first. kind: "books", "members" or "loans", or None for all.

    Raise ValueError for any other kind.
    """
    if kind is not None and kind not in LOG_KINDS:
        raise ValueError("kind must be books, members or loans")
    return [e for e in reversed(LOG) if kind is None or e.kind == kind]


def clear_log():
    """Empty the log and return how many entries there were. Numbers go on."""
    count = len(LOG)
    LOG.clear()
    return count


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
