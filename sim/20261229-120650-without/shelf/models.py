"""Data classes and the in-memory stores."""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from shelf import config

# Every store. reset() empties them all.
STORES = []

DATE_MESSAGE = "on must be a date, YYYY-MM-DD"

# The last book id given out. It only goes up, so no id is given twice.
_last_book_id = 0


def reset():
    """Empty every store, and start the log numbers and book ids again. Tests call this first."""
    global _last_book_id
    for store in STORES:
        store.clear()
    _newest_number[0] = 0
    _last_book_id = 0


def parse_day(text):
    """The date that text spells as YYYY-MM-DD, or ValueError."""
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        raise ValueError(DATE_MESSAGE)
    try:
        date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_MESSAGE)
    return text


def today_text():
    """Today as YYYY-MM-DD."""
    return date.today().isoformat()


def add_days(day, days):
    """The day text YYYY-MM-DD, moved by days, as YYYY-MM-DD."""
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


@dataclass
class Book:
    id: int
    title: str
    author: str
    tags: list = field(default_factory=list)
    isbn: str | None = None
    damage: str | None = None


BOOKS = []
STORES.append(BOOKS)

# Removed books, latest first. Only config.KEEP_REMOVED are kept.
REMOVED = []
STORES.append(REMOVED)


def normalize_tags(tags):
    """Check a list of tags. Return it stripped, lower case, each tag once."""
    if tags is None:
        return []
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    result = []
    for raw in tags:
        tag = raw.strip().lower()
        if (not tag or len(tag) > config.MAX_TAG_LENGTH
                or any(c.isspace() for c in tag)):
            raise ValueError("tags must be a list of words")
        if tag not in result:
            result.append(tag)
    if len(result) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return result


def normalize_isbn(isbn):
    return "".join(str(isbn).split()).replace("-", "")


def add_book(title, author, isbn=None, tags=None):
    """Add a book and return it."""
    global _last_book_id
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    tags = normalize_tags(tags)
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if not isbn.isdigit() or len(isbn) not in config.ISBN_LENGTHS:
            raise ValueError("that is not an isbn")
        if any(book.isbn == isbn for book in BOOKS):
            raise ValueError("the isbn is taken")
    _last_book_id += 1
    book = Book(_last_book_id, title, author, tags=tags, isbn=isbn)
    BOOKS.append(book)
    record("books", "added book %d" % book.id)
    return book


def update_book(book, fields):
    """Change the book by the given fields (any of title, author, tags).

    Only the fields in the dict change. A bad value raises ValueError and
    nothing changes.
    """
    if not fields:
        raise ValueError("nothing to change")
    title, author, tags = book.title, book.author, book.tags
    if "title" in fields or "author" in fields:
        title = fields.get("title", title)
        author = fields.get("author", author)
        if not isinstance(title, str) or not isinstance(author, str) or not title or not author:
            raise ValueError("title and author are needed")
    if "title" in fields and len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    if "tags" in fields:
        tags = normalize_tags(fields["tags"])
    book.title, book.author, book.tags = title, author, tags
    return book


def remove_book(book):
    """Take the book off the shelf, keep it in REMOVED, and return it."""
    BOOKS.remove(book)
    REMOVED.insert(0, book)
    del REMOVED[config.KEEP_REMOVED:]
    return book


def tag_counts():
    """(tag, books) for each tag in use: most used first, equal counts by name."""
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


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
    email: str = None
    suspended: bool = False
    owes: int = 0  # cents of late fines not yet paid


MEMBERS = []
STORES.append(MEMBERS)


def normalize_email(email):
    if not isinstance(email, str):
        raise ValueError("that is not an email address")
    email = email.strip().lower()
    if (len(email) > config.MAX_EMAIL_LENGTH or any(c.isspace() for c in email)
            or email.count("@") != 1 or not all(email.split("@"))):
        raise ValueError("that is not an email address")
    return email


def _unique_email(email, member=None):
    if any(m is not member and m.email == email for m in MEMBERS):
        raise ValueError("the email is taken")


def add_member(name, email=None):
    """Add a member and return it."""
    if not name:
        raise ValueError("name is needed")
    if len(name) > config.MAX_NAME_LENGTH:
        raise ValueError("the name is too long")
    if email is not None:
        email = normalize_email(email)
        _unique_email(email)
    member = Member(len(MEMBERS) + 1, name, email)
    MEMBERS.append(member)
    record("members", "added member %d" % member.id)
    return member


def set_member_email(member, email):
    email = normalize_email(email)
    _unique_email(email, member)
    member.email = email
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


def set_suspended(member_id, suspended=True):
    """Suspend or unsuspend a member and return them, or None when there is no such member."""
    member = find_member(member_id)
    if member is not None:
        member.suspended = bool(suspended)
    return member


AMOUNT_MESSAGE = "amount must be a whole number above 0"


def fine_for(due, on):
    """The fine in cents for a book due on the day due and returned on the day on.

    FINE_PER_DAY for each day after the due day, at most MAX_FINE; 0 when not late.
    """
    late = (date.fromisoformat(on) - date.fromisoformat(due)).days
    if late <= 0:
        return 0
    return min(late * config.FINE_PER_DAY, config.MAX_FINE)


def add_fine(member, amount):
    """The member owes amount more cents. Returns the member."""
    member.owes += amount
    return member


def pay(member, amount):
    """Take amount cents off what the member owes and return the member.

    Raises ValueError when amount is not a whole number above 0, or when it is
    more than the member owes. Nothing changes then.
    """
    if type(amount) is not int or amount < 1:
        raise ValueError(AMOUNT_MESSAGE)
    if amount > member.owes:
        raise ValueError("that is more than the member owes")
    member.owes -= amount
    return member


def fines():
    """The members who owe more than 0, the most first, equal ones by id."""
    owing = [m for m in MEMBERS if m.owes > 0]
    return sorted(owing, key=lambda m: (-m.owes, m.id))


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str = ""  # YYYY-MM-DD
    due: str = ""  # YYYY-MM-DD
    renewals: int = 0
    returned: str | None = None  # YYYY-MM-DD, set when the book comes back


LOANS = []
STORES.append(LOANS)

# Every loan ever made, the oldest first. A returned loan stays here.
HISTORY = []
STORES.append(HISTORY)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def loans_of(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id, on=None):
    """Lend a book and return the loan. on is the day lent (YYYY-MM-DD), today by default.

    The borrower's hold on the book ends.
    """
    lent = today_text() if on is None else on
    loan = Loan(book_id, member_id, lent, add_days(lent, config.LOAN_DAYS), 0)
    LOANS.append(loan)
    HISTORY.append(loan)
    record("loans", "lent book %d to member %d" % (book_id, member_id))
    remove_hold(book_id, member_id)
    return loan


def renew(book_id):
    """Move the due day of the book's loan later and return the loan.

    Raises LookupError when the book is not out, ValueError when no renewals are left.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    loan.due = add_days(loan.due, config.LOAN_DAYS)
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans due before the day on (YYYY-MM-DD), earliest due first.

    Returns a list of (loan, days late) pairs.
    """
    late = sorted((l for l in LOANS if l.due < on), key=lambda l: l.due)
    today = date.fromisoformat(on)
    return [(l, (today - date.fromisoformat(l.due)).days) for l in late]


def is_out(book_id):
    """True when the book is lent to a member."""
    return find_loan(book_id) is not None


SORTS = ("title", "author")


def search_books(text=None, sort=None, available=None):
    """The books that match, in the order asked for.

    text: only books whose title or author contains it, ignoring case.
    sort: "title" or "author", ignoring case, equal ones by id. None keeps id order.
    available: "yes" for books not lent, "no" for books lent, None for both.
    A bad sort or available raises ValueError.
    """
    if sort is not None and sort not in SORTS:
        raise ValueError("sort must be title or author")
    if available not in (None, "yes", "no"):
        raise ValueError("available must be yes or no")
    books = list(BOOKS)
    if text is not None:
        needle = text.lower()
        books = [b for b in books
                 if needle in b.title.lower() or needle in b.author.lower()]
    if available is not None:
        want_out = available == "no"
        books = [b for b in books if is_out(b.id) == want_out]
    if sort is None:
        return sorted(books, key=lambda b: b.id)
    return sorted(books, key=lambda b: (getattr(b, sort).lower(), b.id))


def authors():
    """Each author with its number of books, as (author, count), by name ignoring case."""
    counts = {}
    for book in BOOKS:
        counts[book.author] = counts.get(book.author, 0) + 1
    return sorted(counts.items(), key=lambda item: (item[0].lower(), item[0]))


def give_back(book_id, on=None):
    """End the book's loan and return it. on is the day returned (YYYY-MM-DD), today by default."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    loan.returned = today_text() if on is None else on
    record("loans", "book %d came back" % book_id)
    return loan


def history(member_id=None, book_id=None):
    """The loans made, latest first, only for the member and book given, at most config.HISTORY_LIMIT."""
    entries = [l for l in HISTORY
               if (member_id is None or l.member_id == member_id)
               and (book_id is None or l.book_id == book_id)]
    entries.reverse()
    return entries[:config.HISTORY_LIMIT]


def returns_count():
    """How many loans have been returned so far."""
    return sum(1 for l in HISTORY if l.returned is not None)


def popular():
    """(book id, loans) for the config.POPULAR_COUNT books lent most, most first, equal ones by id.

    Only books lent at least once are counted.
    """
    counts = {}
    for loan in HISTORY:
        counts[loan.book_id] = counts.get(loan.book_id, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return ranked[:config.POPULAR_COUNT]


def title_of(book_id):
    """The title of a book on the shelf or among the removed books, or None."""
    book = find_book(book_id) or next((b for b in REMOVED if b.id == book_id), None)
    return book.title if book is not None else None


def repair(book):
    book.damage = None
    return book


@dataclass
class LogEntry:
    number: int
    kind: str  # "books", "members" or "loans"
    what: str


LOG = []
STORES.append(LOG)
LOG_KINDS = ("books", "members", "loans")
_newest_number = [0]  # the last number handed out; clearing the log does not reset it


def record(kind, what):
    """Write an entry at the end of the log and keep only the newest config.LOG_LIMIT."""
    _newest_number[0] += 1
    LOG.append(LogEntry(_newest_number[0], kind, what))
    excess = len(LOG) - config.LOG_LIMIT
    if excess > 0:
        del LOG[:excess]


def log_entries(kind=None):
    """The log entries, newest first, or only those of one kind. A wrong kind raises ValueError."""
    if kind is None:
        entries = list(LOG)
    elif kind in LOG_KINDS:
        entries = [e for e in LOG if e.kind == kind]
    else:
        raise ValueError("kind must be books, members or loans")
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


def valid_stars(stars):
    """True when stars is a whole number from 1 to MAX_STARS (a bool is not)."""
    return type(stars) is int and 1 <= stars <= config.MAX_STARS


def rate_book(book_id, stars):
    """Add a rating to a book and return the book. LookupError if no such book."""
    if not valid_stars(stars):
        raise ValueError("stars must be a number from 1 to %d" % config.MAX_STARS)
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    RATINGS.append(Rating(book.id, stars))
    return book


def rating_of(book_id):
    """The average of the book's stars rounded to one decimal (None without any), and the count."""
    stars = [r.stars for r in RATINGS if r.book_id == book_id]
    if not stars:
        return None, 0
    average = Decimal(sum(stars)) / Decimal(len(stars))
    rounded = average.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return float(rounded), len(stars)


def rated_books():
    """Each book that has a rating, as (book, rating), in book order."""
    pairs = []
    for book in BOOKS:
        rating, _ = rating_of(book.id)
        if rating is not None:
            pairs.append((book, rating))
    return pairs


def top_books():
    """The TOP_COUNT best rated books, the highest rating first, equal ones by id."""
    pairs = sorted(rated_books(), key=lambda pair: (-pair[1], pair[0].id))
    return [book for book, _ in pairs[:config.TOP_COUNT]]


@dataclass
class Hold:
    book_id: int
    member_id: int


# Holds in queue order, the oldest first, for every book.
HOLDS = []
STORES.append(HOLDS)


def holds_of_book(book_id):
    """The queue of holds on this book, the first in line first."""
    return [h for h in HOLDS if h.book_id == book_id]


def find_hold(book_id, member_id):
    """The member's hold on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def holds_of_member(member_id):
    """How many holds the member has now."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def add_hold(book_id, member_id):
    """Put the member at the end of the book's queue and return the hold."""
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold


def remove_hold(book_id, member_id):
    """End the member's hold on the book and return it, or None when there is none."""
    hold = find_hold(book_id, member_id)
    if hold is not None:
        HOLDS.remove(hold)
    return hold
