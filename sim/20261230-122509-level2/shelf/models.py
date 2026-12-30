"""Data classes and the in-memory stores."""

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


BOOKS = []
STORES.append(BOOKS)


def add_book(title, author):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    book = Book(len(BOOKS) + 1, title, author)
    BOOKS.append(book)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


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


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def lend(book_id, member_id):
    """Lend a book and return the loan."""
    loan = Loan(book_id, member_id)
    LOANS.append(loan)
    return loan


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    return loan


def is_out(book_id):
    """True when the book is lent to a member now."""
    return find_loan(book_id) is not None


def search_books(text="", sort=None, available=None):
    """The books whose title or author contains text (ignoring case).

    sort is "title", "author" or None (by id). available is True for books
    that are not lent, False for lent ones, None for both.
    """
    needle = text.lower()
    found = [
        b for b in BOOKS
        if needle in b.title.lower() or needle in b.author.lower()
    ]
    if available is not None:
        found = [b for b in found if is_out(b.id) != available]
    if sort == "title":
        found.sort(key=lambda b: (b.title.lower(), b.id))
    elif sort == "author":
        found.sort(key=lambda b: (b.author.lower(), b.id))
    else:
        found.sort(key=lambda b: b.id)
    return found


def authors():
    """The authors and their book counts, by name ignoring case.

    Returns a list of (author, count). An author's name is the spelling of
    the first book that has it.
    """
    names = {}
    counts = {}
    for book in BOOKS:
        key = book.author.lower()
        names.setdefault(key, book.author)
        counts[key] = counts.get(key, 0) + 1
    return [(names[key], counts[key]) for key in sorted(names)]
