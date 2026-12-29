"""Data classes and the in-memory stores."""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from shelf import config

# Every store. reset() empties them all.
STORES = []


def reset():
    """Empty every store. Tests call this first."""
    for store in STORES:
        store.clear()
    LOG_NUMBER[0] = 0


@dataclass
class LogEntry:
    number: int
    kind: str
    what: str


# The log: what the library did. Newest entries are last in LOG.
LOG = []
STORES.append(LOG)
LOG_KINDS = ("books", "members", "loans")
# The last number given to an entry. clear_log() does not reset it, so a number is never used twice.
LOG_NUMBER = [0]


def write_log(kind, what):
    """Add an entry to the log and return it. Only the newest config.LOG_LIMIT entries are kept."""
    LOG_NUMBER[0] += 1
    entry = LogEntry(LOG_NUMBER[0], kind, what)
    LOG.append(entry)
    excess = len(LOG) - config.LOG_LIMIT
    if excess > 0:
        del LOG[:excess]
    return entry


def log_entries(kind=None):
    """The log entries, newest first, of one kind or of all kinds."""
    entries = [e for e in LOG if kind is None or e.kind == kind]
    return list(reversed(entries))


def clear_log():
    """Empty the log and return how many entries there were."""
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

# Every id ever given to a book, in order. A removed book keeps its id, so
# the next book always gets a number that no book had before.
ISSUED_BOOK_IDS = []
STORES.append(ISSUED_BOOK_IDS)

# The removed books, the latest last. Only the latest config.KEEP_REMOVED are kept.
REMOVED_BOOKS = []
STORES.append(REMOVED_BOOKS)


def clean_tags(tags):
    """Check a list of tags and return it stripped, lower case, without repeats."""
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    cleaned = []
    for raw in tags:
        tag = raw.strip().lower()
        if (not tag or len(tag) > config.MAX_TAG_LENGTH
                or any(c.isspace() for c in tag)):
            raise ValueError("tags must be a list of words")
        if tag not in cleaned:
            cleaned.append(tag)
    if len(cleaned) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return cleaned


def check_title_author(title, author):
    """Raise ValueError when the title or author is not usable."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")


def add_book(title, author, isbn=None, tags=None):
    """Add a book and return it. No isbn or tags given means none."""
    check_title_author(title, author)
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if len(isbn) not in config.ISBN_LENGTHS:
            raise ValueError("that is not an isbn")
        if any(book.isbn == isbn for book in BOOKS):
            raise ValueError("the isbn is taken")
    cleaned = clean_tags(tags) if tags is not None else []
    book = Book(len(ISSUED_BOOK_IDS) + 1, title, author, isbn, tags=cleaned)
    ISSUED_BOOK_IDS.append(book.id)
    BOOKS.append(book)
    write_log("books", "added book %d" % book.id)
    return book


def update_book(book_id, changes):
    """Change the book from the dict changes, which holds only the keys to change, and return it.

    The keys are "title", "author" and "tags". Raise LookupError for no such book,
    and ValueError (with nothing changed) when there is nothing to change or a value is bad.
    """
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    if not changes:
        raise ValueError("nothing to change")
    title = changes.get("title", book.title)
    author = changes.get("author", book.author)
    check_title_author(title, author)
    tags = clean_tags(changes["tags"]) if "tags" in changes else book.tags
    book.title, book.author, book.tags = title, author, tags
    return book


class BookOut(Exception):
    """The book is lent out, so it cannot be removed."""


def remove_book(book_id):
    """Take a book off the shelves, keep it among the removed books, and return it.

    Return None when there is no such book. Raise BookOut when it is lent out.
    The holds on the book go with it.
    """
    book = find_book(book_id)
    if book is None:
        return None
    if is_out(book.id):
        raise BookOut("the book is out")
    BOOKS.remove(book)
    HOLDS[:] = [h for h in HOLDS if h.book_id != book.id]
    REMOVED_BOOKS.append(book)
    excess = len(REMOVED_BOOKS) - config.KEEP_REMOVED
    if excess > 0:
        del REMOVED_BOOKS[:excess]
    return book


def removed_books():
    """The removed books, the latest removed first, at most config.KEEP_REMOVED of them."""
    kept = REMOVED_BOOKS[max(0, len(REMOVED_BOOKS) - config.KEEP_REMOVED):]
    return list(reversed(kept))


def normalize_isbn(isbn):
    return str(isbn).replace("-", "").replace(" ", "")


def find_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def reference_book(book_id, reference=True):
    """Make a book reference-only, or make it lendable again."""
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    if reference and find_loan(book_id) is not None:
        raise ValueError("the book is out")
    if reference and sum(book.reference for book in BOOKS) >= config.MAX_REFERENCE_BOOKS:
        raise ValueError("too many reference books")
    book.reference = reference
    return book

def books_with_tag(tag):
    """The books that have this tag, ignoring case."""
    tag = tag.strip().lower()
    return [b for b in BOOKS if tag in b.tags]


def tag_counts():
    """(tag, number of books) for each tag in use, most used first, then by name."""
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def is_out(book_id):
    """True when the book is lent out now."""
    return find_loan(book_id) is not None


def find_books(q=None, sort=None, available=None):
    """The books that match the filters, in the order asked for.

    q: text that the title or author must contain, ignoring case.
    sort: "title" or "author" (ignoring case, equal ones by id), or None for id order.
    available: "yes" for books not lent, "no" for books lent, or None for all.
    Raise ValueError when sort or available is another value.
    """
    if sort not in (None, "title", "author"):
        raise ValueError("sort must be title or author")
    if available not in (None, "yes", "no"):
        raise ValueError("available must be yes or no")
    books = list(BOOKS)
    if q:
        text = q.lower()
        books = [b for b in books if text in b.title.lower() or text in b.author.lower()]
    if available == "yes":
        books = [b for b in books if not is_out(b.id)]
    elif available == "no":
        books = [b for b in books if is_out(b.id)]
    if sort == "title":
        books.sort(key=lambda b: (b.title.lower(), b.id))
    elif sort == "author":
        books.sort(key=lambda b: (b.author.lower(), b.id))
    else:
        books.sort(key=lambda b: b.id)
    return books


def authors():
    """(author, number of books) for each author, by name ignoring case."""
    found = {}
    for book in BOOKS:
        key = book.author.lower()
        if key not in found:
            found[key] = [book.author, 0]
        found[key][1] += 1
    return [(name, count) for _, (name, count) in sorted(found.items())]


@dataclass
class Member:
    id: int
    name: str
    email: str = None
    suspended: bool = False
    owes: int = 0  # cents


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
    write_log("members", "added member %d" % member.id)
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


DATE_MESSAGE = "on must be a date, YYYY-MM-DD"


class NotOut(Exception):
    """The book is not out, so it cannot be renewed."""


class NoRenewalsLeft(Exception):
    """The loan has been renewed MAX_RENEWALS times already."""


def parse_date(text):
    """Read a YYYY-MM-DD date. Raise ValueError when it is not one."""
    if not isinstance(text, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise ValueError(DATE_MESSAGE)
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(DATE_MESSAGE)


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
    lent: date
    due: date
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


@dataclass
class Entry:
    """One loan made, kept after the book comes back. returned is None while the book is out."""
    book_id: int
    member_id: int
    lent: date
    returned: date | None = None


HISTORY = []
STORES.append(HISTORY)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def count_loans(member_id):
    """How many books this member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id, on=None):
    """Lend a book on the day on (today by default) and return the loan."""
    lent = on or date.today()
    loan = Loan(book_id, member_id, lent, lent + timedelta(days=config.LOAN_DAYS))
    LOANS.append(loan)
    HISTORY.append(Entry(book_id, member_id, lent))
    write_log("loans", "lent book %d to member %d" % (book_id, member_id))
    return loan


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan."""
    loan = find_loan(book_id)
    if loan is None:
        raise NotOut("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise NoRenewalsLeft("no renewals left")
    loan.due = loan.due + timedelta(days=config.LOAN_DAYS)
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans due before the day on, earliest due first, as (loan, days late) pairs."""
    late = [(l, (on - l.due).days) for l in LOANS if l.due < on]
    late.sort(key=lambda pair: pair[0].due)
    return late


def give_back(book_id, on=None):
    """End the book's loan on the day on (today by default), record the return, and return the loan."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    open_entry = next(e for e in reversed(HISTORY)
                      if e.book_id == book_id and e.returned is None)
    open_entry.returned = on or date.today()
    write_log("loans", "book %d came back" % book_id)
    return loan


def history(member_id=None, book_id=None):
    """The loans made, latest first, for the member and/or book asked for, at most HISTORY_LIMIT."""
    entries = [e for e in reversed(HISTORY)
               if (member_id is None or e.member_id == member_id)
               and (book_id is None or e.book_id == book_id)]
    return entries[:config.HISTORY_LIMIT]


def returns_count():
    """How many books have come back so far."""
    return sum(1 for e in HISTORY if e.returned is not None)


def popular():
    """(book, loans) for the POPULAR_COUNT books lent most often, most first, equal ones by book id.
    Only books lent at least once are counted."""
    counts = {}
    for entry in HISTORY:
        counts[entry.book_id] = counts.get(entry.book_id, 0) + 1
    ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    return [(find_book(book_id), count) for book_id, count in ranked[:config.POPULAR_COUNT]]


def fine_for(loan, on):
    """The fine in cents for returning the loan on the day on: FINE_PER_DAY for each day after
    the due day, at most MAX_FINE, and 0 when not late."""
    days_late = max((on - loan.due).days, 0)
    return min(days_late * config.FINE_PER_DAY, config.MAX_FINE)


def pay(member_id, amount):
    """Take amount cents off the member's debt and return the member.

    Raise LookupError for no such member, ValueError for an amount that is not a whole
    number above 0 or more than the member owes.
    """
    if type(amount) is not int or amount < 1:
        raise ValueError("amount must be a whole number above 0")
    member = find_member(member_id)
    if member is None:
        raise LookupError("no such member")
    if amount > member.owes:
        raise ValueError("that is more than the member owes")
    member.owes -= amount
    return member


def members_who_owe():
    """The members who owe more than 0, the most first, equal ones by id."""
    owing = [m for m in MEMBERS if m.owes > 0]
    owing.sort(key=lambda m: (-m.owes, m.id))
    return owing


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
