"""Data classes and the in-memory stores."""

from dataclasses import dataclass, field
import re

from datetime import date, timedelta

from shelf import config

# Every store. reset() empties them all.
STORES = []

# The number of the last log entry made. It only goes up, so a number is
# never used twice (clear_log() keeps it; reset() starts again from 1).
_last_log_number = 0

# The number of the last book id given. It only goes up, so an id is never
# given to a second book, even after a book is removed.
_last_book_id = 0


def reset():
    """Empty every store. Tests call this first."""
    global _last_log_number, _last_book_id
    for store in STORES:
        store.clear()
    _last_log_number = 0
    _last_book_id = 0


@dataclass
class Book:
    id: int
    title: str
    author: str
    reference: bool = False
    isbn: str | None = None
    tags: list = field(default_factory=list)


BOOKS = []
STORES.append(BOOKS)

REFERENCE_BOOKS = []
STORES.append(REFERENCE_BOOKS)


def clean_tags(tags):
    if not isinstance(tags, (list, tuple)) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    cleaned = []
    for tag in tags:
        tag = tag.strip().lower()
        if not tag or len(tag) > config.MAX_TAG_LENGTH or any(c.isspace() for c in tag):
            raise ValueError("tags must be a list of words")
        if tag not in cleaned:
            cleaned.append(tag)
    if len(cleaned) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return cleaned


def normalize_isbn(isbn):
    if not isinstance(isbn, str):
        raise ValueError("that is not an isbn")
    value = re.sub(r"[- ]", "", isbn)
    if not value.isdigit() or len(value) not in config.ISBN_LENGTHS:
        raise ValueError("that is not an isbn")
    return value


def add_book(title, author, isbn=None, tags=()):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    tags = clean_tags(tags)
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if find_isbn(isbn) is not None:
            raise ValueError("the isbn is taken")
    global _last_book_id
    _last_book_id += 1
    book = Book(_last_book_id, title, author, isbn=isbn, tags=tags)
    BOOKS.append(book)
    record("books", "added book %d" % book.id)
    return book


def change_book(book, title=None, author=None, tags=None):
    """Change the title, author and/or tags of a book (None keeps a value).

    Raise ValueError, changing nothing, when a value is not allowed.
    """
    if title is None:
        title = book.title
    if author is None:
        author = book.author
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    if tags is None:
        tags = list(book.tags)
    else:
        tags = clean_tags(tags)
    book.title, book.author, book.tags = title, author, tags
    return book


# The books that were removed, the latest removed first. Only the newest
# config.KEEP_REMOVED are kept.
REMOVED = []
STORES.append(REMOVED)


def remove_book(book):
    """Take a book off the shelf, keeping it in REMOVED. Return the book."""
    BOOKS.remove(book)
    REMOVED.insert(0, book)
    del REMOVED[config.KEEP_REMOVED:]
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def set_reference(book, reference):
    """Set whether a book stays in the library and return it."""
    if reference:
        if not book.reference:
            book.reference = True
            REFERENCE_BOOKS.append(book)
    else:
        if book.reference:
            book.reference = False
            REFERENCE_BOOKS.remove(book)
    return book
 
def find_isbn(isbn):
    return next((b for b in BOOKS if b.isbn == isbn), None)


def books_with_tag(tag):
    return [b for b in BOOKS if tag.strip().lower() in b.tags]


def tag_counts():
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


@dataclass
class Member:
    id: int
    name: str
    email: str = None
    suspended: bool = False
    owes: int = 0  # the fines the member owes, in whole cents


MEMBERS = []
STORES.append(MEMBERS)


def normalize_email(email):
    if not isinstance(email, str):
        raise ValueError("that is not an email address")
    email = email.strip().lower()
    if (len(email) > config.MAX_EMAIL_LENGTH or email.count("@") != 1
            or any(char.isspace() for char in email)
            or not all(email.split("@"))):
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
    record("members", "added member %d" % member.id)
    return member


def set_member_email(member, email):
    email = normalize_email(email)
    if any(other is not member and other.email == email for other in MEMBERS):
        raise ValueError("the email is taken")
    member.email = email
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


DATE_MESSAGE ="on must be a date, YYYY-MM-DD"
_DATE_SHAPE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_date(text):
    """The date that text (YYYY-MM-DD) names. Raise ValueError when it names none."""
    if not isinstance(text, str) or not _DATE_SHAPE.fullmatch(text):
        raise ValueError(DATE_MESSAGE)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_MESSAGE)


class NotOut(ValueError):
    """The book is not out, so it cannot be renewed."""


class NoRenewals(ValueError):
    """The loan has used up its renewals."""


def set_suspended(member, suspended):
    """Suspend the member, or end the suspension. Return the member."""
    member.suspended = bool(suspended)
    return member


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str = ""     # the day the book was lent, YYYY-MM-DD
    due: str = ""      # the day it is due back, YYYY-MM-DD
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


@dataclass
class HistoryEntry:
    book_id: int
    member_id: int
    lent: str = ""             # the day the book was lent, YYYY-MM-DD
    returned: str | None = None  # the day it came back; None while it is out


# Every loan ever made, the oldest first. Never shortened; the API and the
# command line show only the latest config.HISTORY_LIMIT of them.
HISTORY = []
STORES.append(HISTORY)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def count_loans(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id, lent=None):
    """Lend a book and return the loan. lent is a date; today by default."""
    lent = lent or date.today()
    due = lent + timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent.isoformat(), due.isoformat())
    LOANS.append(loan)
    HISTORY.append(HistoryEntry(book_id, member_id, loan.lent))
    record("loans", "lent book %d to member %d" % (book_id, member_id))
    return loan


def give_back(book_id, on=None):
    """End the book's loan on the day on (today by default) and return the loan."""
    on = on or date.today()
    loan = find_loan(book_id)
    LOANS.remove(loan)
    for entry in reversed(HISTORY):
        if entry.book_id == book_id and entry.returned is None:
            entry.returned = on.isoformat()
            break
    record("loans", "book %d came back" % book_id)
    return loan


def history(member_id=None, book_id=None):
    """The loans made, the latest first, at most config.HISTORY_LIMIT of them.

    member_id and book_id (None means any) keep only the loans of that member
    or of that book.
    """
    found = [e for e in reversed(HISTORY)
             if (member_id is None or e.member_id == member_id)
             and (book_id is None or e.book_id == book_id)]
    return found[:config.HISTORY_LIMIT]


def returns_count():
    """How many books have come back so far."""
    return sum(1 for e in HISTORY if e.returned is not None)


def popular_books():
    """(book id, number of loans) for the books lent most often, most first.

    Equal ones go by book id. Only books lent at least once are listed, and
    at most config.POPULAR_COUNT of them.
    """
    counts = {}
    for entry in HISTORY:
        counts[entry.book_id] = counts.get(entry.book_id, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return ranked[:config.POPULAR_COUNT]


def find_any_book(book_id):
    """The book on the shelf or a removed one with this id, or None."""
    book = find_book(book_id)
    if book is None:
        book = next((b for b in REMOVED if b.id == book_id), None)
    return book


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan."""
    loan = find_loan(book_id)
    if loan is None:
        raise NotOut("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise NoRenewals("no renewals left")
    loan.due = (parse_date(loan.due) + timedelta(days=config.LOAN_DAYS)).isoformat()
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans whose due day is earlier than the date on, earliest due first."""
    late = [l for l in LOANS if parse_date(l.due) < on]
    return sorted(late, key=lambda l: parse_date(l.due))


def days_late(loan, on):
    """How many days the loan is past its due day on the date on."""
    return (on - parse_date(loan.due)).days


def fine_for(loan, on):
    """The fine in cents for returning the loan on the date on: FINE_PER_DAY
    for each day after the due day, at most MAX_FINE, and 0 when not late."""
    late = days_late(loan, on)
    if late <= 0:
        return 0
    return min(late * config.FINE_PER_DAY, config.MAX_FINE)


def add_fine(member, amount):
    """The member owes this much more (in cents). Return the member."""
    member.owes += amount
    return member


def pay_fine(member, amount):
    """Take this many cents off what the member owes. Return the member.

    Raise ValueError, changing nothing, when the amount is not a whole number
    above 0 or is more than the member owes.
    """
    if not isinstance(amount, int) or isinstance(amount, bool) or amount < 1:
        raise ValueError("amount must be a whole number above 0")
    if amount > member.owes:
        raise ValueError("that is more than the member owes")
    member.owes -= amount
    return member


def fines_owed():
    """The members who owe more than 0, the most owed first, equal ones by id."""
    owing = [m for m in MEMBERS if m.owes > 0]
    return sorted(owing, key=lambda m: (-m.owes, m.id))


@dataclass
class Hold:
    book_id: int
    member_id: int


# Holds of a book form a queue, the oldest first: the order of this list.
HOLDS = []
STORES.append(HOLDS)


def holds_on(book_id):
    """The holds of this book, the first in the queue first."""
    return [h for h in HOLDS if h.book_id == book_id]


def find_hold(book_id, member_id):
    """The member's hold on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def count_holds(member_id):
    """How many holds the member has now."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def add_hold(book_id, member_id):
    """Put the member at the end of the book's queue and return the hold."""
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold


def remove_hold(hold):
    """Take a hold out of its queue and return it."""
    HOLDS.remove(hold)
    return hold


def position(hold):
    """The place of a hold in its queue, 1 is next."""
    return holds_on(hold.book_id).index(hold) + 1


def is_out(book_id):
    """True when the book is lent to a member now."""
    return find_loan(book_id) is not None


SORTS = ("title", "author")


def check_sort(sort):
    """Return sort (None, title or author); raise ValueError for another value."""
    if sort is not None and sort not in SORTS:
        raise ValueError("sort must be title or author")
    return sort


def select_books(text="", sort=None, available=None):
    """The books whose title or author contains text (ignoring case).

    sort is None (by id), "title" or "author" (ignoring case, ties by id).
    available is None (all), True (not lent) or False (lent).
    """
    check_sort(sort)
    text = text.lower()
    books = [b for b in BOOKS
             if text in b.title.lower() or text in b.author.lower()]
    if available is not None:
        books = [b for b in books if is_out(b.id) != available]
    if sort == "title":
        books.sort(key=lambda b: (b.title.lower(), b.id))
    elif sort == "author":
        books.sort(key=lambda b: (b.author.lower(), b.id))
    else:
        books.sort(key=lambda b: b.id)
    return books


def authors():
    """One (author, number of books) per author, by name ignoring case."""
    counts = {}
    for book in BOOKS:
        counts[book.author] = counts.get(book.author, 0) + 1
    return sorted(counts.items(), key=lambda item: item[0].lower())


@dataclass
class LogEntry:
    number: int
    kind: str  # one of LOG_KINDS
    what: str


LOG = []
STORES.append(LOG)
LOG_KINDS = ("books", "members", "loans")


def record(kind, what):
    """Add an entry to the log. Only the newest LOG_LIMIT entries are kept."""
    global _last_log_number
    _last_log_number += 1
    LOG.append(LogEntry(_last_log_number, kind, what))
    excess = len(LOG) - config.LOG_LIMIT
    if excess > 0:
        del LOG[:excess]


def log_entries(kind=None):
    """The entries of this kind (all of them when kind is None), newest first."""
    entries = [e for e in LOG if kind is None or e.kind == kind]
    return list(reversed(entries))


def clear_log():
    """Empty the log and return how many entries there were."""
    count = len(LOG)
    LOG.clear()
    return count


@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def add_rating(book_id, stars):
    """Rate a book with whole stars from 1 to MAX_STARS and return the rating."""
    valid = (
        isinstance(stars, int)
        and not isinstance(stars, bool)
        and 1 <= stars <= config.MAX_STARS
    )
    if not valid:
        raise ValueError("stars must be a number from 1 to %d" % config.MAX_STARS)
    rating = Rating(book_id, stars)
    RATINGS.append(rating)
    return rating


def book_rating(book_id):
    """The book's rating (its stars' average rounded to one decimal, or None)
    and how many ratings it got."""
    stars = [r.stars for r in RATINGS if r.book_id == book_id]
    if not stars:
        return None, 0
    return round(sum(stars) / len(stars), 1), len(stars)
