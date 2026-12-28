"""Data classes and the in-memory stores."""

from dataclasses import dataclass

from shelf import config

# Every store. reset() empties them all.
STORES = []


def reset():
    """Empty every store. Tests call this first."""
    for store in STORES:
        store.clear()


# Ratings: one Rating per star given to a book. A book's rating is the
# average of its stars (see book_rating).
@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def rate_book(book_id, stars):
    """Add one rating of stars to a book and return the rating."""
    if find_book(book_id) is None:
        raise LookupError("no such book")
    if not valid_stars(stars):
        raise ValueError("stars must be a number from 1 to %d" % config.MAX_STARS)
    rating = Rating(book_id, int(stars))
    RATINGS.append(rating)
    return rating


def valid_stars(value):
    """True for a whole number from 1 to MAX_STARS (a bool is not one)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return float(value).is_integer() and 1 <= value <= config.MAX_STARS


def rating_count(book):
    """How many ratings the book got."""
    return sum(1 for r in RATINGS if r.book_id == book.id)


def book_rating(book):
    """The average of the book's stars rounded to one decimal, or None."""
    stars = [r.stars for r in RATINGS if r.book_id == book.id]
    if not stars:
        return None
    return round(sum(stars) / len(stars), 1)


def top_books():
    """The best rated books, the highest rating first, equal ones by id."""
    rated = [b for b in BOOKS if book_rating(b) is not None]
    rated.sort(key=lambda b: (-book_rating(b), b.id))
    return rated[:config.TOP_COUNT]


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
