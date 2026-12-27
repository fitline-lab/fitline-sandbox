"""Data classes and the in-memory stores."""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from shelf import config

# Every store. reset() empties them all.
STORES = []

DATE_ERROR = "on must be a date, YYYY-MM-DD"


def reset():
    """Empty every store. Tests call this first."""
    for store in STORES:
        store.clear()


def parse_date(text):
    """The date that text spells as YYYY-MM-DD. Raise ValueError when it is not one."""
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        raise ValueError(DATE_ERROR)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_ERROR) from None


def today_text():
    """Today as YYYY-MM-DD."""
    return date.today().isoformat()


def add_days(text, days):
    """The day days after the date text, as YYYY-MM-DD."""
    return (parse_date(text) + timedelta(days=days)).isoformat()


@dataclass
class Book:
    id: int
    title: str
    author: str
    isbn: str | None = None
    tags: list = field(default_factory=list)


BOOKS = []
STORES.append(BOOKS)


def normalize_tags(tags):
    """Check a book's tags and return them as words: stripped, lower case, each once."""
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    words = []
    for tag in tags:
        word = tag.strip().lower()
        if not word or any(c.isspace() for c in word) or len(word) > config.MAX_TAG_LENGTH:
            raise ValueError("tags must be a list of words")
        if word not in words:
            words.append(word)
    if len(words) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return words


def add_book(title, author, isbn=None, tags=None):
    """Add a book and return it. tags is a list of words, or None."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if len(isbn) not in config.ISBN_LENGTHS:
            raise ValueError("that is not an isbn")
        if find_isbn(isbn) is not None:
            raise ValueError("the isbn is taken")
    words = normalize_tags([] if tags is None else tags)
    book = Book(len(BOOKS) + 1, title, author, isbn, words)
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


def books_tagged(tag):
    """The books with this tag, ignoring case."""
    tag = tag.strip().lower()
    return [b for b in BOOKS if tag in b.tags]


def tag_counts():
    """Each tag in use with the number of books that have it: (tag, count), most used first."""
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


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
    lent: str  # YYYY-MM-DD
    due: str  # YYYY-MM-DD
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def lend(book_id, member_id, on=None):
    """Lend a book on the day on (today when None; checked by the caller) and return the loan."""
    lent = today_text() if on is None else parse_date(on).isoformat()
    loan = Loan(book_id, member_id, lent, add_days(lent, config.LOAN_DAYS))
    LOANS.append(loan)
    return loan


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    return loan


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan."""
    loan = find_loan(book_id)
    loan.due = add_days(loan.due, config.LOAN_DAYS)
    loan.renewals += 1
    return loan


def overdue_loans(on):
    """The loans whose due day is earlier than on (YYYY-MM-DD), the earliest due first."""
    late = [l for l in LOANS if l.due < on]
    return sorted(late, key=lambda l: l.due)


def days_late(loan, on):
    """How many days after its due day the loan is on the day on."""
    return (parse_date(on) - parse_date(loan.due)).days
