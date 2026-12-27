"""Data classes and the in-memory stores."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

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
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def stars_ok(stars):
    """True when stars is a whole number from 1 to MAX_STARS."""
    return type(stars) is int and 1 <= stars <= config.MAX_STARS


def rate_book(book_id, stars):
    """Record one rating of a book and return it."""
    rating = Rating(book_id, stars)
    RATINGS.append(rating)
    return rating


def book_rating(book):
    """The average of the book's stars rounded to one decimal, or None."""
    stars = [r.stars for r in RATINGS if r.book_id == book.id]
    if not stars:
        return None
    average = Decimal(sum(stars)) / Decimal(len(stars))
    return float(average.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def rating_count(book):
    """How many ratings the book got."""
    return sum(1 for r in RATINGS if r.book_id == book.id)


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


def set_suspended(member_id, suspended):
    """Suspend or unsuspend a member and return it, or None when there is no such member."""
    member = find_member(member_id)
    if member is not None:
        member.suspended = suspended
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
