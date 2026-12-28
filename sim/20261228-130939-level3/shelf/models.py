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


SORTS = ("title", "author")


def select_books(books, q=None, sort=None, available=None):
    """The books that match, in order.

    books: the books to choose from, for example list(BOOKS).
    q: text that the title or the author must contain, ignoring case.
    sort: "title" or "author", ignoring case, equal ones by id; None keeps id order.
    available: "yes" for books that are not lent, "no" for lent ones; None for all.
    Raise ValueError when sort or available is not one of the allowed values.
    """
    if sort is not None and sort not in SORTS:
        raise ValueError("sort must be title or author")
    if available not in (None, "yes", "no"):
        raise ValueError("available must be yes or no")
    chosen = sorted(books, key=lambda b: b.id)
    if q is not None:
        needle = q.lower()
        chosen = [b for b in chosen
                  if needle in b.title.lower() or needle in b.author.lower()]
    if available is not None:
        want_out = available == "no"
        chosen = [b for b in chosen if is_out(b.id) == want_out]
    if sort is not None:
        chosen = sorted(chosen, key=lambda b: (getattr(b, sort).lower(), b.id))
    return chosen


def authors():
    """Each author with the number of books, as (author, count), by name ignoring case.

    The name is the spelling of the author's first book.
    """
    counts = {}
    for book in sorted(BOOKS, key=lambda b: b.id):
        key = book.author.lower()
        if key not in counts:
            counts[key] = [book.author, 0]
        counts[key][1] += 1
    return [(name, n) for _, (name, n) in sorted(counts.items())]


def is_out(book_id):
    """True when the book is lent to a member now."""
    return find_loan(book_id) is not None
