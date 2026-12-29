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


@dataclass
class Member:
    id: int
    name: str
    email: str = None
    suspended: bool = False


MEMBERS = []
STORES.append(MEMBERS)


def normalize_email(email):
    if not isinstance(email, str):
        raise ValueError("that is not an email address")
    email = email.strip().lower()
    if (len(email) > config.MAX_EMAIL_LENGTH or email.count("@") != 1 or
            any(char.isspace() for char in email)):
        raise ValueError("that is not an email address")
    local, domain = email.split("@")
    if not local or not domain:
        raise ValueError("that is not an email address")
    return email


def add_member(name, email=None):
    """Add a member and return it."""
    if not name:
        raise ValueError("name is needed")
    if len(name) > config.MAX_NAME_LENGTH:
        raise ValueError("the name is too long")
    if email is not None:
        email = normalize_email(email)
        if any(member.email == email for member in MEMBERS):
            raise ValueError("the email is taken")
    member = Member(len(MEMBERS) + 1, name, email)
    MEMBERS.append(member)
    return member


def set_member_email(member, email):
    email = normalize_email(email)
    if any(other.id != member.id and other.email == email for other in MEMBERS):
        raise ValueError("the email is taken")
    member.email = email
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
class Hold:
    book_id: int
    member_id: int


# The holds of each book form a queue, the oldest first.
HOLDS = []
STORES.append(HOLDS)


def holds_for(book_id):
    """The queue of holds on this book, the oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def find_hold(book_id, member_id):
    """The hold of this member on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def hold_position(book_id, member_id):
    """The place of this member in the queue of the book (1 is next), or None."""
    for position, hold in enumerate(holds_for(book_id), 1):
        if hold.member_id == member_id:
            return position
    return None


def count_holds(member_id):
    """How many holds this member has now."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def add_hold(book_id, member_id):
    """Put a member in the queue for a book and return the hold."""
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold


def cancel_hold(book_id, member_id):
    """Remove a hold and return it, or None if there is no such hold."""
    hold = find_hold(book_id, member_id)
    if hold is not None:
        HOLDS.remove(hold)
    return hold


def end_hold(book_id, member_id):
    """End the hold of this member on this book, if there is one (the member borrowed it)."""
    return cancel_hold(book_id, member_id)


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


@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def rate_book(book_id, stars):
    """Rate a book and return it. Raises ValueError for bad stars, LookupError for no such book."""
    if type(stars) is not int or not 1 <= stars <= config.MAX_STARS:
        raise ValueError("stars must be a number from 1 to %d" % config.MAX_STARS)
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    RATINGS.append(Rating(book_id, stars))
    return book


def rating_count(book_id):
    """How many ratings the book got."""
    return sum(1 for r in RATINGS if r.book_id == book_id)


def average_rating(book_id):
    """The average of the book's stars, rounded to one decimal (half up), or None without ratings."""
    stars = [r.stars for r in RATINGS if r.book_id == book_id]
    if not stars:
        return None
    average = Decimal(sum(stars)) / Decimal(len(stars))
    return float(average.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
