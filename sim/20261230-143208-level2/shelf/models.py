"""Data classes and the in-memory stores."""

import datetime
import re
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP

from shelf import config

# Every store. reset() empties them all.
STORES = []
DATE_ERROR = "on must be a date, YYYY-MM-DD"
DATE_SHAPE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def today():
    return datetime.date.today()


def parse_date(text):
    if not isinstance(text, str) or not DATE_SHAPE.fullmatch(text):
        raise ValueError(DATE_ERROR)
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_ERROR) from None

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


@dataclass
class Book:
    id: int
    title: str
    author: str
    isbn: str | None = None
    damage: str | None = None
    reference: bool = False
    tags: list = field(default_factory=list)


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


def normalize_tags(tags):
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
    if isinstance(isbn, (list, tuple)) and tags == ():
        tags, isbn = isbn, None
    kept_tags = normalize_tags(tags)
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if any(book.isbn == isbn for book in BOOKS):
            raise ValueError("the isbn is taken")
    global _last_book_id
    _last_book_id += 1
    book = Book(_last_book_id, title, author, isbn=isbn, tags=kept_tags)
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
    if sort not in (None, "title", "author"):
        raise ValueError("sort must be title or author")
    books = list(BOOKS)
    if text is not None:
        needle = text.lower()
        books = [book for book in books
                 if needle in book.title.lower() or needle in book.author.lower()]
    if available is not None:
        books = [book for book in books
                 if (find_loan(book.id) is None) == available]
    if sort:
        books.sort(key=lambda book: (getattr(book, sort).lower(), book.id))
    return books


def authors():
    found = {}
    for book in BOOKS:
        found.setdefault(book.author.lower(), [book.author, 0])[1] += 1
    return sorted(((name, count) for name, count in found.values()),
                  key=lambda row: row[0].lower())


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
    email: str = None
    suspended: bool = False
    owes: int = 0  # money owed, in cents


MEMBERS = []
STORES.append(MEMBERS)


def normalize_email(email):
    if not isinstance(email, str):
        raise ValueError("that is not an email address")
    email = email.strip().lower()
    if (len(email) > config.MAX_EMAIL_LENGTH or email.count("@") != 1
            or any(ch.isspace() for ch in email)
            or not all(email.split("@"))):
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
    """Set a member's suspension and return the member, or None."""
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
    lent: str = ""
    due: str = ""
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
    """Lend a book and return the loan."""
    lent = on if on is not None else today()
    due = lent + datetime.timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent.isoformat(), due.isoformat())
    LOANS.append(loan)
    HISTORY.append(loan)
    record("loans", "lent book %d to member %d" % (book_id, member_id))
    return loan


def renew(book_id):
    loan = find_loan(book_id)
    if loan is None:
        raise ValueError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    loan.due = (parse_date(loan.due) +
                datetime.timedelta(days=config.LOAN_DAYS)).isoformat()
    loan.renewals += 1
    return loan


def overdue(on):
    late = []
    for loan in LOANS:
        due = parse_date(loan.due)
        if due < on:
            late.append((loan, (on - due).days))
    return sorted(late, key=lambda pair: pair[0].due)


def give_back(book_id, damage=None, on=None):
    """End the book's loan, optionally recording damage and return date."""
    loan = find_loan(book_id)
    loan.returned = (on if on is not None else today()).isoformat()
    record("loans", "book %d came back" % book_id)
    LOANS.remove(loan)
    book = find_book(book_id)
    book.damage = damage
    return loan


def repair(book_id):
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    if book.damage is None:
        raise ValueError("the book is not damaged")
    book.damage = None
    return book


def fine_for(loan, on):
    """The fine for returning the loan on the date on: FINE_PER_DAY for each day after
    the due day, at most MAX_FINE. 0 when not late."""
    days_late = (on - parse_date(loan.due)).days
    if days_late <= 0:
        return 0
    return min(days_late * config.FINE_PER_DAY, config.MAX_FINE)


def take_payment(member, amount):
    """Take amount (a whole number of cents above 0) off what the member owes, and return the member.

    Raise ValueError when the amount is not that, or when it is more than the member owes.
    """
    if not isinstance(amount, int) or isinstance(amount, bool) or amount < 1:
        raise ValueError("amount must be a whole number above 0")
    if amount > member.owes:
        raise ValueError("that is more than the member owes")
    member.owes -= amount
    return member


def fines():
    """The members who owe more than 0, the most first, equal ones by id."""
    return sorted((m for m in MEMBERS if m.owes > 0), key=lambda m: (-m.owes, m.id))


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
    stars = [rating.stars for rating in RATINGS if rating.book_id == book_id]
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
    """The loans made, latest first, at most config.HISTORY_LIMIT of them."""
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
    """Return books lent most often, with their loan counts."""
    counts = {}
    for loan in HISTORY:
        counts[loan.book_id] = counts.get(loan.book_id, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [(find_book(book_id), n) for book_id, n in ranked[:config.POPULAR_COUNT]]
