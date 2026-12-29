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
    isbn: str | None = None


BOOKS = []
STORES.append(BOOKS)


def add_book(title, author, isbn=None):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if len(isbn) not in config.ISBN_LENGTHS:
            raise ValueError("that is not an isbn")
        if any(book.isbn == isbn for book in BOOKS):
            raise ValueError("the isbn is taken")
    book = Book(len(BOOKS) + 1, title, author, isbn)
    BOOKS.append(book)
    return book


def normalize_isbn(isbn):
    return str(isbn).replace("-", "").replace(" ", "")


def find_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def is_out(book_id):
    """True when the book is lent out now."""
    return find_loan(book_id) is not None


def find_books(q=None, sort=None, available=None):
    """The books that match the filters, in the order asked for.

    q: text that the title or author must contain, ignoring case.
    sort: "title" or "author" (ignoring case, equal ones by id), or None for id order.
    available: "yes" for books not lent, "no" for books lent, or None for all.
    Raise ValueError when sort or available is another value.
    """
    if sort not in (None, "title", "author"):
        raise ValueError("sort must be title or author")
    if available not in (None, "yes", "no"):
        raise ValueError("available must be yes or no")
    books = list(BOOKS)
    if q:
        text = q.lower()
        books = [b for b in books if text in b.title.lower() or text in b.author.lower()]
    if available == "yes":
        books = [b for b in books if not is_out(b.id)]
    elif available == "no":
        books = [b for b in books if is_out(b.id)]
    if sort == "title":
        books.sort(key=lambda b: (b.title.lower(), b.id))
    elif sort == "author":
        books.sort(key=lambda b: (b.author.lower(), b.id))
    else:
        books.sort(key=lambda b: b.id)
    return books


def authors():
    """(author, number of books) for each author, by name ignoring case."""
    found = {}
    for book in BOOKS:
        key = book.author.lower()
        if key not in found:
            found[key] = [book.author, 0]
        found[key][1] += 1
    return [(name, count) for _, (name, count) in sorted(found.items())]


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


def suspend_member(member_id, suspended=True):
    """Suspend or unsuspend a member and return the member, or None if there is no such member."""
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


def count_loans(member_id):
    """How many books this member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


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
