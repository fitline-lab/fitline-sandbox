"""Data classes and the in-memory stores."""

from dataclasses import dataclass
import re

from shelf import config

# Every store. reset() empties them all.
STORES = []


def reset():
    """Empty every store. Tests call this first."""
    global _last_log_number
    for store in STORES:
        store.clear()
    _last_log_number = 0


@dataclass
class Book:
    id: int
    title: str
    author: str
    isbn: str = None


BOOKS = []
STORES.append(BOOKS)


def normalize_isbn(isbn):
    if not isinstance(isbn, str):
        return None
    value = re.sub(r"[-\\s]", "", isbn)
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
    add_log("books", "added book %d" % book.id)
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
    add_log("members", "added member %d" % member.id)
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


def set_suspended(member_id, suspended=True):
    """Suspend or unsuspend the member and return them, or None when there is no such member."""
    member = find_member(member_id)
    if member is not None:
        member.suspended = bool(suspended)
    return member


def count_loans(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def rate_book(book_id, stars):
    """Rate a book and return it. LookupError for no such book, ValueError for bad stars."""
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    valid = isinstance(stars, int) and not isinstance(stars, bool)
    if not valid or not 1 <= stars <= config.MAX_STARS:
        raise ValueError("stars must be a number from 1 to %d" % config.MAX_STARS)
    RATINGS.append(Rating(book_id, stars))
    return book


def rating_of(book_id):
    """The average of the book's stars rounded to one decimal, or None without any."""
    stars = [r.stars for r in RATINGS if r.book_id == book_id]
    if not stars:
        return None
    return round(sum(stars) / len(stars), 1)


def rating_count(book_id):
    """How many ratings the book got."""
    return sum(1 for r in RATINGS if r.book_id == book_id)


def top_books(count):
    """The count best rated books, the highest rating first, equal ones by id."""
    rated = []
    for book in BOOKS:
        rating = rating_of(book.id)
        if rating is not None:
            rated.append((rating, book))
    rated.sort(key=lambda pair: (-pair[0], pair[1].id))
    return [book for _, book in rated[:count]]


@dataclass
class Loan:
    book_id: int
    member_id: int


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def lend(book_id, member_id):
    """Lend a book and return the loan."""
    loan = Loan(book_id, member_id)
    LOANS.append(loan)
    add_log("loans", "lent book %d to member %d" % (book_id, member_id))
    return loan


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    add_log("loans", "book %d came back" % loan.book_id)
    return loan


@dataclass
class LogEntry:
    number: int
    kind: str  # "books", "members" or "loans"
    what: str


# The log, oldest first. Only the newest config.LOG_LIMIT entries are kept.
LOG = []
STORES.append(LOG)
LOG_KINDS = ("books", "members", "loans")
_last_log_number = 0


def add_log(kind, what):
    """Write an entry at the end of the log, and drop the oldest past config.LOG_LIMIT."""
    global _last_log_number
    _last_log_number += 1
    LOG.append(LogEntry(_last_log_number, kind, what))
    excess = len(LOG) - config.LOG_LIMIT
    if excess > 0:
        del LOG[:excess]


def log_entries(kind=None):
    """The entries, newest first, of one kind or of all kinds. ValueError for another kind."""
    if kind is not None and kind not in LOG_KINDS:
        raise ValueError("kind must be books, members or loans")
    return [e for e in reversed(LOG) if kind is None or e.kind == kind]


def clear_log():
    """Empty the log and return how many entries it had. Numbers go on."""
    count = len(LOG)
    LOG.clear()
    return count
