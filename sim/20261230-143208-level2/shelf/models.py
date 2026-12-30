"""Data classes and the in-memory stores."""

import datetime
import re
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from shelf import config

# Every store. reset() empties them all.
STORES = []

DATE_ERROR = "on must be a date, YYYY-MM-DD"
DATE_SHAPE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


# The last id given to a book. It only goes up, so a removed book's id is never given again.
_last_book_id = 0


def reset():
    """Empty every store, restart the log numbers and start book ids from 1 again.
    Tests call this first."""
    global _last_book_id, _last_log_number
    for store in STORES:
        store.clear()
    _last_book_id = 0
    _last_log_number = 0


# The log: what happened, numbered from 1. Only the newest config.LOG_LIMIT entries are kept.
@dataclass
class LogEntry:
    number: int
    kind: str  # "books", "members" or "loans"
    what: str


LOG = []
STORES.append(LOG)
LOG_KINDS = ("books", "members", "loans")
_last_log_number = 0


def record(kind, what):
    """Add an entry to the log, and drop the oldest ones past config.LOG_LIMIT."""
    global _last_log_number
    _last_log_number += 1
    LOG.append(LogEntry(_last_log_number, kind, what))
    del LOG[:max(0, len(LOG) - config.LOG_LIMIT)]


def log_entries(kind=None):
    """The log entries, newest first; only of this kind when kind is given.

    Raise ValueError for a kind that is not books, members or loans.
    """
    if kind is not None and kind not in LOG_KINDS:
        raise ValueError("kind must be books, members or loans")
    entries = [e for e in LOG if kind is None or e.kind == kind]
    return list(reversed(entries))


def clear_log():
    """Empty the log and return how many entries it had. Numbers go on."""
    count = len(LOG)
    LOG.clear()
    return count


def today():
    """Today's date."""
    return datetime.date.today()


def parse_date(text):
    """The date that text spells as YYYY-MM-DD. Raise ValueError otherwise."""
    if not isinstance(text, str) or not DATE_SHAPE.fullmatch(text):
        raise ValueError(DATE_ERROR)
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_ERROR) from None


@dataclass
class Book:
    id: int
    title: str
    author: str
    isbn: str | None = None
    tags: list = field(default_factory=list)


BOOKS = []
STORES.append(BOOKS)


def normalize_isbn(isbn):
    if not isinstance(isbn, str):
        raise ValueError("that is not an isbn")
    normalized = isbn.replace("-", "").replace(" ", "")
    if not normalized.isdigit() or len(normalized) not in config.ISBN_LENGTHS:
        raise ValueError("that is not an isbn")
    return normalized


def normalize_tags(tags):
    """The tags as a book keeps them: stripped, lower case, each once, in the
    order first given. Raise ValueError when they are not a list of words, or
    when there are too many."""
    if not isinstance(tags, (list, tuple)) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    kept = []
    for given in tags:
        tag = given.strip().lower()
        if not tag or any(c.isspace() for c in tag) or len(tag) > config.MAX_TAG_LENGTH:
            raise ValueError("tags must be a list of words")
        if tag not in kept:
            kept.append(tag)
    if len(kept) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return kept


def add_book(title, author, isbn=None, tags=()):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if any(book.isbn == isbn for book in BOOKS):
            raise ValueError("the isbn is taken")
    kept = normalize_tags(tags)
    global _last_book_id
    _last_book_id += 1
    book = Book(_last_book_id, title, author, isbn=isbn, tags=kept)
    BOOKS.append(book)
    record("books", "added book %d" % book.id)
    return book


def update_book(book_id, changes):
    """Change the given fields of a book and return it.

    changes: a dict with some of "title", "author", "tags"; the others stay as they are.
    Return None when there is no such book. Raise ValueError, and change nothing,
    when there is nothing to change or a value is bad.
    """
    book = find_book(book_id)
    if book is None:
        return None
    if not changes:
        raise ValueError("nothing to change")
    title = changes.get("title", book.title)
    author = changes.get("author", book.author)
    if not isinstance(title, str) or not isinstance(author, str) or not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    tags = normalize_tags(changes["tags"]) if "tags" in changes else None
    book.title = title
    book.author = author
    if tags is not None:
        book.tags = tags
    return book


# The books taken off the shelf, oldest first. Only the latest config.KEEP_REMOVED are kept.
REMOVED_BOOKS = []
STORES.append(REMOVED_BOOKS)


def remove_book(book_id):
    """Take a book off the shelf, keep it as removed, and return it.

    Return None when there is no such book. Raise ValueError when the book is out.
    """
    book = find_book(book_id)
    if book is None:
        return None
    if find_loan(book.id) is not None:
        raise ValueError("the book is out")
    BOOKS.remove(book)
    REMOVED_BOOKS.append(book)
    del REMOVED_BOOKS[:max(0, len(REMOVED_BOOKS) - config.KEEP_REMOVED)]
    return book


def removed_books():
    """The removed books that are kept, the latest removed first."""
    kept = REMOVED_BOOKS[max(0, len(REMOVED_BOOKS) - config.KEEP_REMOVED):]
    return list(reversed(kept))


def has_tag(book, tag):
    """True when the book has this tag, ignoring case and spaces around it."""
    return tag.strip().lower() in book.tags


def tag_counts():
    """[(tag, number of books with it)], the most used first, then by name."""
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def find_books(text=None, sort=None, available=None):
    """The books that fit the search, in order.

    text: only books whose title or author contains it, ignoring case.
    sort: "title" or "author", ignoring case, equal ones by id; None keeps id order.
    available: True for the books that are not lent, False for the lent ones.
    Raise ValueError for a bad sort.
    """
    if sort not in (None, "title", "author"):
        raise ValueError("sort must be title or author")
    books = list(BOOKS)
    if text is not None:
        needle = text.lower()
        books = [b for b in books if needle in b.title.lower() or needle in b.author.lower()]
    if available is not None:
        books = [b for b in books if (find_loan(b.id) is None) == available]
    if sort is not None:
        books.sort(key=lambda b: (getattr(b, sort).lower(), b.id))
    return books


def authors():
    """The authors with their number of books, as (author, count), by name ignoring case.

    Authors are told apart ignoring case; the name shown is the one of the lowest-id book.
    """
    found = {}
    for book in BOOKS:
        entry = found.setdefault(book.author.lower(), [book.author, 0])
        entry[1] += 1
    return sorted(((name, count) for name, count in found.values()), key=lambda row: row[0].lower())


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
            any(ch.isspace() for ch in email) or
            not all(email.split("@"))):
        raise ValueError("that is not an email address")
    return email


def find_member_by_email(email):
    email = normalize_email(email)
    return next((m for m in MEMBERS if m.email == email), None)


def add_member(name, email=None):
    """Add a member and return it."""
    if not name:
        raise ValueError("name is needed")
    if len(name) > config.MAX_NAME_LENGTH:
        raise ValueError("the name is too long")
    if email is not None:
        email = normalize_email(email)
        if find_member_by_email(email) is not None:
            raise ValueError("the email is taken")
    member = Member(len(MEMBERS) + 1, name, email)
    MEMBERS.append(member)
    record("members", "added member %d" % member.id)
    return member


def set_member_email(member, email):
    email = normalize_email(email)
    other = find_member_by_email(email)
    if other is not None and other is not member:
        raise ValueError("the email is taken")
    member.email = email
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


def suspend(member_id, flag=True):
    """Set a member's suspension and return the member, or None when there is no such member."""
    member = find_member(member_id)
    if member is not None:
        member.suspended = flag
    return member


@dataclass
class Hold:
    book_id: int
    member_id: int


HOLDS = []
STORES.append(HOLDS)


def holds_for(book_id):
    """The holds on this book, oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def find_hold(book_id, member_id):
    """The hold of this member on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def hold_count(member_id):
    """How many holds the member has now."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def place_hold(book_id, member_id):
    """Add a hold at the end of the queue and return its position (1 is next)."""
    HOLDS.append(Hold(book_id, member_id))
    return len(holds_for(book_id))


def cancel_hold(book_id, member_id):
    """Remove a hold and return it, or None when there is none."""
    hold = find_hold(book_id, member_id)
    if hold is not None:
        HOLDS.remove(hold)
    return hold


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str = ""  # YYYY-MM-DD
    due: str = ""  # YYYY-MM-DD
    renewals: int = 0
    returned: str = ""  # YYYY-MM-DD, empty while the book is out


LOANS = []
STORES.append(LOANS)

# Every loan made, oldest first. A loan here is the same object as in LOANS while it is out.
HISTORY = []
STORES.append(HISTORY)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def loan_count(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id, on=None):
    """Lend a book on the date on (a date; today by default) and return the loan."""
    lent = on if on is not None else today()
    due = lent + datetime.timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent.isoformat(), due.isoformat())
    LOANS.append(loan)
    HISTORY.append(loan)
    record("loans", "lent book %d to member %d" % (book_id, member_id))
    return loan


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan.

    Raise ValueError when the book is not out or has no renewals left.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise ValueError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    due = parse_date(loan.due) + datetime.timedelta(days=config.LOAN_DAYS)
    loan.due = due.isoformat()
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans due before the date on, earliest due first.

    Return (loan, days_late) pairs.
    """
    late = []
    for loan in LOANS:
        due = parse_date(loan.due)
        if due < on:
            late.append((loan, (on - due).days))
    return sorted(late, key=lambda pair: pair[0].due)


def give_back(book_id, on=None):
    """End the book's loan on the date on (a date; today by default) and return the loan."""
    loan = find_loan(book_id)
    loan.returned = (on if on is not None else today()).isoformat()
    record("loans", "book %d came back" % book_id)
    LOANS.remove(loan)
    return loan


@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def rate_book(book_id, stars):
    """Rate a book and return it. Raise LookupError for no such book,
    ValueError for stars that are not a whole number from 1 to MAX_STARS."""
    if type(stars) is not int or not 1 <= stars <= config.MAX_STARS:
        raise ValueError("stars must be a number from 1 to %d" % config.MAX_STARS)
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    RATINGS.append(Rating(book_id, stars))
    return book


def rating_stats(book_id):
    """The rating (the average of the stars, rounded half up to one decimal,
    or None without any) and the number of ratings, as (rating, count)."""
    stars = [r.stars for r in RATINGS if r.book_id == book_id]
    if not stars:
        return None, 0
    average = Decimal(sum(stars)) / Decimal(len(stars))
    rounded = average.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return float(rounded), len(stars)


def top_books():
    """The config.TOP_COUNT best rated books, the highest rating first,
    equal ones by id. Books without a rating are left out."""
    rated = []
    for book in BOOKS:
        rating, _ = rating_stats(book.id)
        if rating is not None:
            rated.append((rating, book))
    rated.sort(key=lambda pair: (-pair[0], pair[1].id))
    return [book for _, book in rated[:config.TOP_COUNT]]


def history(member_id=None, book_id=None):
    """The loans made, latest first, at most config.HISTORY_LIMIT of them.

    member_id and book_id keep only the loans of that member or of that book.
    """
    loans = [
        l for l in reversed(HISTORY)
        if (member_id is None or l.member_id == member_id)
        and (book_id is None or l.book_id == book_id)
    ]
    return loans[:config.HISTORY_LIMIT]


def returns_count():
    """How many loans have ended so far."""
    return sum(1 for l in HISTORY if l.returned)


def popular_books():
    """[(book, number of loans)] for the books lent most often, at most config.POPULAR_COUNT.

    Only books lent at least once. Most loans first, equal ones by book id.
    """
    counts = {}
    for loan in HISTORY:
        counts[loan.book_id] = counts.get(loan.book_id, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [(find_book(book_id), n) for book_id, n in ranked[:config.POPULAR_COUNT]]
