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
    reference: bool = False


BOOKS = []
STORES.append(BOOKS)

REFERENCE_BOOKS = []
STORES.append(REFERENCE_BOOKS)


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
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def set_reference(book_id, reference=True):
    """Make a book a reference book, or make it lendable again."""
    if book_id is None:
        raise ValueError("id is needed")
    book = find_book(book_id)
    if book is None:
        raise ValueError("no such book")
    if reference and find_loan(book_id) is not None:
        raise ValueError("the book is out")
    if reference and not book.reference:
        if len(REFERENCE_BOOKS) >= config.MAX_REFERENCE_BOOKS:
            raise ValueError("too many reference books")
        book.reference = True
        REFERENCE_BOOKS.append(book)
    elif not reference and book.reference:
        book.reference = False
        REFERENCE_BOOKS.remove(book)
    return book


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


def suspend(member_id, flag=True):
    """Set a member's suspension and return the member, or None."""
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
    return loan


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    return loan
