"""Data classes and the in-memory stores."""

from dataclasses import dataclass

import datetime
import re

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


# Search and availability. They read BOOKS and LOANS, defined below.

def search_books(books, text=None, sort=None, available=None):
    """The given books that match, in the order asked for.

    text: only books whose title or author contains it, ignoring case.
    sort: "title" or "author", ignoring case, equal ones by id. None keeps id order.
    available: True for books that are not lent, False for lent ones, None for all.
    """
    books = list(books)
    if text is not None:
        needle = text.casefold()
        books = [b for b in books
                 if needle in b.title.casefold() or needle in b.author.casefold()]
    if available is not None:
        out = {loan.book_id for loan in LOANS}
        books = [b for b in books if (b.id in out) != available]
    if sort == "title":
        books.sort(key=lambda b: (b.title.casefold(), b.id))
    elif sort == "author":
        books.sort(key=lambda b: (b.author.casefold(), b.id))
    return books


def authors():
    """(author, number of books) for each author, by name ignoring case."""
    counts = {}
    for book in BOOKS:
        counts[book.author] = counts.get(book.author, 0) + 1
    return sorted(counts.items(), key=lambda item: item[0].casefold())


def is_out(book_id):
    """True when the book is lent out now."""
    return find_loan(book_id) is not None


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


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def normalize_isbn(isbn):
    return "".join(str(isbn).split()).replace("-", "")


def find_book_by_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


@dataclass
class Member:
    id: int
    name: str
    suspended: bool = False
    owes: int = 0  # cents of late fines not paid yet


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


DATE_MESSAGE = "on must be a date, YYYY-MM-DD"
DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_date(text):
    """The day that text (YYYY-MM-DD) names. Raise ValueError if it names none."""
    if not isinstance(text, str) or not DATE_PATTERN.fullmatch(text):
        raise ValueError(DATE_MESSAGE)
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_MESSAGE)


def today():
    """Today's day as YYYY-MM-DD text."""
    return datetime.date.today().isoformat()


def set_suspended(member, suspended):
    """Suspend the member, or end the suspension, and return the member."""
    member.suspended = suspended
    return member


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str
    due: str
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def loan_count(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id):
    """Lend a book today and return the loan."""
    loan = Loan(book_id, member_id, "", "")
    set_lent(loan, today())
    LOANS.append(loan)
    return loan


def set_lent(loan, on):
    """Set the day a loan was lent (YYYY-MM-DD) and so its due day. Return the loan."""
    lent_day = parse_date(on)
    loan.lent = lent_day.isoformat()
    loan.due = (lent_day + datetime.timedelta(days=config.LOAN_DAYS)).isoformat()
    return loan


def give_back(book_id, on=None):
    """End the book's loan on the day `on` (a date, default today).

    Add the late fine to the member's debt. Return (loan, fine) in cents.
    Raise LookupError when the book is not out, and ValueError when `on` is
    not a date. Nothing changes when either is raised.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    returned = parse_date(today() if on is None else on)
    fine = fine_for(loan, returned)
    loan_member = find_member(loan.member_id)
    if loan_member is not None:
        loan_member.owes += fine
    LOANS.remove(loan)
    return loan, fine


def fine_for(loan, returned):
    """The fine in cents for returning the loan on the day `returned` (a date).

    FINE_PER_DAY for each day after the due day, at most MAX_FINE; 0 when not late.
    """
    days_late = (returned - parse_date(loan.due)).days
    if days_late <= 0:
        return 0
    return min(days_late * config.FINE_PER_DAY, config.MAX_FINE)


def valid_amount(value):
    """True for a whole number of cents, 1 or more (a bool is not one)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return float(value).is_integer() and value >= 1


def pay(member_id, amount):
    """Take `amount` cents off the member's debt and return the member.

    Raise LookupError when there is no such member, and ValueError when the
    amount is not a whole number above 0 or is more than the member owes.
    """
    member = find_member(member_id)
    if member is None:
        raise LookupError("no such member")
    if not valid_amount(amount):
        raise ValueError("amount must be a whole number above 0")
    if amount > member.owes:
        raise ValueError("that is more than the member owes")
    member.owes -= int(amount)
    return member


def debtors():
    """The members who owe more than 0, the most first, equal ones by id."""
    owing = [m for m in MEMBERS if m.owes > 0]
    owing.sort(key=lambda m: (-m.owes, m.id))
    return owing


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan.

    Raise LookupError when the book is not out, and ValueError when the loan
    has no renewals left.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    due_day = parse_date(loan.due) + datetime.timedelta(days=config.LOAN_DAYS)
    loan.due = due_day.isoformat()
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans whose due day is before the day `on` (a date), earliest due first.

    Return a list of (loan, days_late) pairs.
    """
    late = []
    for loan in LOANS:
        due_day = parse_date(loan.due)
        if due_day < on:
            late.append((due_day, loan, (on - due_day).days))
    late.sort(key=lambda item: item[0])
    return [(loan, days) for _, loan, days in late]
