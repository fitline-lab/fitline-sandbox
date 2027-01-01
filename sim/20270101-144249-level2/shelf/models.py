"""Data classes and the in-memory stores."""

import re
from dataclasses import dataclass
from datetime import date, timedelta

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


def set_suspended(member_id, suspended=True):
    """Suspend or unsuspend the member and return them, or None when there is no such member."""
    member = find_member(member_id)
    if member is not None:
        member.suspended = bool(suspended)
    return member


def count_loans(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


DATE_ON_ERROR = "on must be a date, YYYY-MM-DD"
_DAY_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_day(text):
    """The date for text YYYY-MM-DD. Raise ValueError when it is not one."""
    if not isinstance(text, str) or not _DAY_TEXT.fullmatch(text):
        raise ValueError(DATE_ON_ERROR)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_ON_ERROR)


def today_text():
    """Today as YYYY-MM-DD."""
    return date.today().isoformat()


class NotOut(Exception):
    """The book is not out, so it cannot be renewed."""


class NoRenewalsLeft(Exception):
    """The loan has used all its renewals."""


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
    lent: str
    due: str
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def lend(book_id, member_id, on=None):
    """Lend a book on the day on (YYYY-MM-DD, today by default); return the loan."""
    lent = on or today_text()
    due = parse_day(lent) + timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent, due.isoformat())
    LOANS.append(loan)
    return loan


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    return loan


def fine_for(loan, on):
    """The fine for returning the loan on the date on: FINE_PER_DAY for each day after the due day, at most MAX_FINE."""
    days_late = (on - parse_day(loan.due)).days
    if days_late <= 0:
        return 0
    return min(days_late * config.FINE_PER_DAY, config.MAX_FINE)


def return_book(book_id, on=None):
    """Take the book back on the date on (YYYY-MM-DD, today by default).

    Add the fine to the member's owes and return (loan, fine).
    Raise NotOut when the book is not out.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise NotOut()
    day = parse_day(on or today_text())
    fine = fine_for(loan, day)
    give_back(book_id)
    member = find_member(loan.member_id)
    if member is not None:
        member.owes += fine
    return loan, fine


def pay(member_id, amount):
    """Take amount cents off what the member owes and return the member.

    Raise ValueError when amount is not a whole number above 0 or is more
    than the member owes, LookupError when there is no such member.
    """
    valid = isinstance(amount, int) and not isinstance(amount, bool) and amount >= 1
    if not valid:
        raise ValueError("amount must be a whole number above 0")
    member = find_member(member_id)
    if member is None:
        raise LookupError("no such member")
    if amount > member.owes:
        raise ValueError("that is more than the member owes")
    member.owes -= amount
    return member


def fines():
    """The members who owe more than 0, the most first, equal ones by id."""
    owing = [m for m in MEMBERS if m.owes > 0]
    return sorted(owing, key=lambda m: (-m.owes, m.id))


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan.

    Raise NotOut when the book is not out, NoRenewalsLeft when the loan has
    been renewed MAX_RENEWALS times already.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise NotOut()
    if loan.renewals >= config.MAX_RENEWALS:
        raise NoRenewalsLeft()
    due = parse_day(loan.due) + timedelta(days=config.LOAN_DAYS)
    loan.due = due.isoformat()
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans whose due day is earlier than the date on (a date), earliest due first."""
    late = [l for l in LOANS if parse_day(l.due) < on]
    return sorted(late, key=lambda l: l.due)
