"""Data classes and the in-memory stores."""

import datetime
import re
from dataclasses import dataclass, field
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
    tags: list = field(default_factory=list)


BOOKS = []
STORES.append(BOOKS)

REFERENCE_BOOKS = []
STORES.append(REFERENCE_BOOKS)


def clean_tags(tags):
    """Return the tags stripped, lower case, without repeats, in the order given.

    Raise ValueError when tags is not a list of words, or when there are too many.
    """
    if tags is None:
        return []
    if not isinstance(tags, list):
        raise ValueError("tags must be a list of words")
    cleaned = []
    for tag in tags:
        if not isinstance(tag, str):
            raise ValueError("tags must be a list of words")
        tag = tag.strip().lower()
        if (not tag or len(tag.split()) != 1
                or len(tag) > config.MAX_TAG_LENGTH):
            raise ValueError("tags must be a list of words")
        if tag not in cleaned:
            cleaned.append(tag)
    if len(cleaned) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return cleaned


def normalize_isbn(isbn):
    if isbn is None:
        return None
    isbn = isbn.replace("-", "").replace(" ", "")
    if not isbn.isdigit() or len(isbn) not in config.ISBN_LENGTHS:
        raise ValueError("that is not an isbn")
    return isbn


def add_book(title, author, isbn=None, tags=None):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    tags = clean_tags(tags)
    isbn = normalize_isbn(isbn)
    if isbn is not None and any(b.isbn == isbn for b in BOOKS):
        raise ValueError("the isbn is taken")
    book = Book(len(BOOKS) + 1, title, author, isbn=isbn, tags=tags)
    BOOKS.append(book)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def books_with_tag(tag):
    """The books that have this tag, ignoring case."""
    tag = tag.strip().lower()
    return [b for b in BOOKS if tag in b.tags]


def tag_counts():
    """[(tag, number of books with it)], most used first, then by tag name."""
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def select_books(text=None, sort=None, available=None):
    """The books that match, in order.

    text: only books whose title or author contains it, ignoring case.
    sort: "title" or "author", ignoring case, equal ones by id; None keeps id order.
    available: "yes" for books not lent, "no" for lent ones, None for both.
    Raise ValueError for a bad sort or available.
    """
    if sort not in (None, "title", "author"):
        raise ValueError("sort must be title or author")
    if available not in (None, "yes", "no"):
        raise ValueError("available must be yes or no")
    books = sorted(BOOKS, key=lambda b: b.id)
    if text:
        needle = text.lower()
        books = [b for b in books
                 if needle in b.title.lower() or needle in b.author.lower()]
    if available is not None:
        want_out = available == "no"
        books = [b for b in books if is_out(b.id) == want_out]
    if sort is not None:
        books = sorted(books, key=lambda b: (getattr(b, sort).lower(), b.id))
    return books


def authors():
    """(author, number of books) for each author, by name ignoring case.

    The name is spelled as the author's first book (lowest id) spells it.
    """
    groups = {}
    for book in sorted(BOOKS, key=lambda b: b.id):
        key = book.author.lower()
        if key not in groups:
            groups[key] = [book.author, 0]
        groups[key][1] += 1
    return [(name, count) for _, (name, count) in sorted(groups.items())]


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


DATE_ERROR = "on must be a date, YYYY-MM-DD"


def parse_date(text):
    """The date that text spells as YYYY-MM-DD, or ValueError."""
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        raise ValueError(DATE_ERROR)
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_ERROR) from None


def today():
    """Today's date as a datetime.date."""
    return datetime.date.today()


@dataclass
class Hold:
    book_id: int
    member_id: int


# Holds, in the order they were made: for each book, the queue, oldest first.
HOLDS = []
STORES.append(HOLDS)


def holds_of(book_id):
    """The queue of holds on this book, oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def find_hold(book_id, member_id):
    """The hold of this member on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def hold_count(member_id):
    """How many holds this member has now."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def hold_position(book_id, member_id):
    """The place of this member in the queue of the book (1 is next), or None."""
    for position, hold in enumerate(holds_of(book_id), 1):
        if hold.member_id == member_id:
            return position
    return None


def add_hold(book_id, member_id):
    """Put a member in the queue for a book and return the hold."""
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold


def remove_hold(book_id, member_id):
    """End a hold and return it, or None when there is none."""
    hold = find_hold(book_id, member_id)
    if hold is not None:
        HOLDS.remove(hold)
    return hold


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str  # YYYY-MM-DD, the day the book was lent
    due: str  # YYYY-MM-DD, lent plus config.LOAN_DAYS, moved on each renewal
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def is_out(book_id):
    """True when the book is lent now."""
    return find_loan(book_id) is not None


def loan_count(member_id):
    """How many books this member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id, on=None):
    """Lend a book and return the loan. on is the day lent (a date, or today)."""
    lent = today() if on is None else on
    due = lent + datetime.timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent.isoformat(), due.isoformat())
    LOANS.append(loan)
    HISTORY.append(LoanRecord(book_id, member_id, lent.isoformat()))
    return loan


def give_back(book_id, on=None):
    """End the book's loan and return it. on is the day returned (a date, or today)."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    returned = today() if on is None else on
    record = next(r for r in reversed(HISTORY)
                  if r.book_id == book_id and r.returned is None)
    record.returned = returned.isoformat()
    return loan


@dataclass
class LoanRecord:
    book_id: int
    member_id: int
    lent: str  # YYYY-MM-DD, the day the book was lent
    returned: str | None = None  # YYYY-MM-DD, the day it came back; None while out


# Every loan ever made, in the order made.
HISTORY = []
STORES.append(HISTORY)


def history(member_id=None, book_id=None):
    """The loan records that match, latest made first, at most config.HISTORY_LIMIT."""
    records = [r for r in reversed(HISTORY)
               if (member_id is None or r.member_id == member_id)
               and (book_id is None or r.book_id == book_id)]
    return records[:config.HISTORY_LIMIT]


def returns_count():
    """How many loans have been returned so far."""
    return sum(1 for r in HISTORY if r.returned is not None)


def popular():
    """(book id, number of loans) for the books lent most often, at most
    config.POPULAR_COUNT, most first, equal ones by book id. Only books lent at least once.
    """
    counts = {}
    for record in HISTORY:
        counts[record.book_id] = counts.get(record.book_id, 0) + 1
    ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    return ranked[:config.POPULAR_COUNT]


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan.

    Raise LookupError when the book is not out, ValueError when the loan has
    no renewals left.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    due = parse_date(loan.due) + datetime.timedelta(days=config.LOAN_DAYS)
    loan.due = due.isoformat()
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans whose due day is earlier than on, earliest due first.

    Return a list of (loan, days_late) pairs. on is a datetime.date.
    """
    late = []
    for loan in LOANS:
        due = parse_date(loan.due)
        if due < on:
            late.append((loan, (on - due).days))
    late.sort(key=lambda pair: parse_date(pair[0].due))
    return late
