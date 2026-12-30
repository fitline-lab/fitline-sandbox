"""Data classes and the in-memory stores."""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from shelf import config

# Every store. reset() empties them all.
STORES = []


def reset():
    """Empty every store. Tests call this first."""
    for store in STORES:
        store.clear()


DATE_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_date(text):
    """The day that text (YYYY-MM-DD) names, or None when it is not a date."""
    if not isinstance(text, str) or not DATE_TEXT.fullmatch(text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def day_or_today(text):
    """The day that text names; today when text is None. None when text is not a date."""
    if text is None:
        return date.today()
    return parse_date(text)


@dataclass
class Book:
    id: int
    title: str
    author: str
    isbn: str | None = None
    reference: bool = False
    damage: str | None = None
    tags: list = field(default_factory=list)


BOOKS = []
STORES.append(BOOKS)

REFERENCE_BOOKS = []
STORES.append(REFERENCE_BOOKS)

# Every id ever given to a book, in order. An id is never given twice, so a
# removed book's id is not reused.
BOOK_IDS = []
STORES.append(BOOK_IDS)

# The books removed, the latest last. Only the latest config.KEEP_REMOVED are kept.
REMOVED_BOOKS = []
STORES.append(REMOVED_BOOKS)

def clean_tags(tags):
    """The tags as they are kept: stripped, lower case, each once, in the order
    first given. Raise ValueError when they are not valid."""
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    cleaned = []
    for given in tags:
        tag = given.strip().lower()
        if not tag or any(c.isspace() for c in tag) or len(tag) > config.MAX_TAG_LENGTH:
            raise ValueError("tags must be a list of words")
        if tag not in cleaned:
            cleaned.append(tag)
    if len(cleaned) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return cleaned


def normalize_isbn(isbn):
    if not isinstance(isbn, str):
        raise ValueError("that is not an isbn")
    value = isbn.replace("-", "").replace(" ", "")
    if not value.isdigit() or len(value) not in config.ISBN_LENGTHS:
        raise ValueError("that is not an isbn")
    return value


def add_book(title, author, isbn=None, tags=None):
    """Add a book and return it. tags is a list of words, or None for none."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    cleaned = clean_tags([] if tags is None else tags)
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if find_isbn(isbn) is not None:
            raise ValueError("the isbn is taken")
    book = Book(BOOK_IDS[-1] + 1 if BOOK_IDS else 1, title, author, isbn, tags=cleaned)
    BOOK_IDS.append(book.id)
    BOOKS.append(book)
    return book


def update_book(book, changes):
    """Change the title, author and/or tags of a book from changes, a dict with only the
    keys to change, and return the book. Raise ValueError, changing nothing, when there
    is nothing to change or a change is not valid."""
    if not changes:
        raise ValueError("nothing to change")
    title = changes.get("title", book.title)
    author = changes.get("author", book.author)
    if not title or not author or not isinstance(title, str) or not isinstance(author, str):
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    tags = clean_tags(changes["tags"]) if "tags" in changes else list(book.tags)
    book.title, book.author, book.tags = title, author, tags
    return book


def remove_book(book):
    """Take a book out of the library, keep it as a removed book, and return it. Its
    holds end. Raise ValueError when the book is out."""
    if is_out(book.id):
        raise ValueError("the book is out")
    BOOKS.remove(book)
    if book in REFERENCE_BOOKS:
        REFERENCE_BOOKS.remove(book)
    HOLDS[:] = [h for h in HOLDS if h.book_id != book.id]
    REMOVED_BOOKS.append(book)
    excess = len(REMOVED_BOOKS) - config.KEEP_REMOVED
    if excess > 0:
        del REMOVED_BOOKS[:excess]
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def books_with_tag(tag):
    """The books that have this tag, ignoring case."""
    tag = tag.strip().lower()
    return [b for b in BOOKS if tag in b.tags]


def tag_counts():
    """[(tag, number of books with it)], the most used first, equal numbers by name."""
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def set_reference(book, reference):
    """Make a book a reference book, or make it lendable."""
    if reference and book not in REFERENCE_BOOKS:
        REFERENCE_BOOKS.append(book)
    elif not reference and book in REFERENCE_BOOKS:
        REFERENCE_BOOKS.remove(book)
    book.reference = reference


def find_isbn(isbn):
    """The book with this ISBN, or None."""
    return next((b for b in BOOKS if b.isbn == isbn), None)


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
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


def set_member_email(member, email):
    email = normalize_email(email)
    if any(other is not member and other.email == email for other in MEMBERS):
        raise ValueError("the email is taken")
    member.email = email

def set_suspended(member_id, suspended):
    """Suspend or unsuspend a member and return it, or None when there is no such member."""
    member = find_member(member_id)
    if member is not None:
        member.suspended = bool(suspended)
    return member


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str  # the day lent, YYYY-MM-DD
    due: str  # the day it is due, YYYY-MM-DD
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


@dataclass
class LogEntry:
    number: int
    what: str


LOG = []
STORES.append(LOG)
_NEXT_LOG_NUMBER = 1


def log(what):
    """Record an event, retaining only the newest configured entries."""
    global _NEXT_LOG_NUMBER
    entry = LogEntry(_NEXT_LOG_NUMBER, what)
    _NEXT_LOG_NUMBER += 1
    LOG.append(entry)
    del LOG[:-config.LOG_LIMIT]
    return entry


def clear_log():
    count = len(LOG)
    LOG.clear()
    return count


def count_loans(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


@dataclass
class HistoryEntry:
    book_id: int
    member_id: int
    lent: str  # the day lent, YYYY-MM-DD
    returned: str | None = None  # the day returned, YYYY-MM-DD; None while out


HISTORY = []
STORES.append(HISTORY)


def lend(book_id, member_id, lent):
    """Lend a book on the day lent (a date) and return the loan."""
    due = lent + timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent.isoformat(), due.isoformat())
    LOANS.append(loan)
    HISTORY.append(HistoryEntry(book_id, member_id, lent.isoformat()))
    return loan


def give_back(book_id, returned=None):
    """End the book's loan on the day returned (a date; today when None) and return the loan."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    day = date.today() if returned is None else returned
    for entry in reversed(HISTORY):
        if (entry.book_id == book_id and entry.member_id == loan.member_id
                and entry.returned is None):
            entry.returned = day.isoformat()
            break
    return loan


def is_out(book_id):
    """True when the book is lent to a member now."""
    return find_loan(book_id) is not None


def search_books(text="", sort=None, available=None):
    """The books whose title or author contains text (ignoring case).

    sort is "title", "author" or None (by id). available is True for books
    that are not lent, False for lent ones, None for both.
    """
    needle = text.lower()
    found = [
        b for b in BOOKS
        if needle in b.title.lower() or needle in b.author.lower()
    ]
    if available is not None:
        found = [b for b in found if is_out(b.id) != available]
    if sort == "title":
        found.sort(key=lambda b: (b.title.lower(), b.id))
    elif sort == "author":
        found.sort(key=lambda b: (b.author.lower(), b.id))
    else:
        found.sort(key=lambda b: b.id)
    return found


def authors():
    """The authors and their book counts, by name ignoring case.

    Returns a list of (author, count). An author's name is the spelling of
    the first book that has it.
    """
    names = {}
    counts = {}
    for book in BOOKS:
        key = book.author.lower()
        names.setdefault(key, book.author)
        counts[key] = counts.get(key, 0) + 1
    return [(names[key], counts[key]) for key in sorted(names)]


def history(member_id=None, book_id=None):
    """The loans made, the latest first, at most HISTORY_LIMIT of them.

    Only the loans of member_id and of book_id are kept when they are given.
    """
    entries = [
        e for e in reversed(HISTORY)
        if (member_id is None or e.member_id == member_id)
        and (book_id is None or e.book_id == book_id)
    ]
    return entries[:config.HISTORY_LIMIT]


def count_returns():
    """How many books have been returned so far."""
    return sum(1 for e in HISTORY if e.returned is not None)


def popular_books():
    """[(book, number of loans)] for the books lent at least once, the most lent first,
    equal numbers by book id, at most POPULAR_COUNT of them."""
    counts = {}
    for entry in HISTORY:
        counts[entry.book_id] = counts.get(entry.book_id, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    pairs = [(find_book(book_id), number) for book_id, number in ranked]
    # A removed book is no longer in the library, so it is not listed.
    return [(book, number) for book, number in pairs if book is not None][:config.POPULAR_COUNT]


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan.

    Raises LookupError when the book is not out, and ValueError when the
    loan has no renewals left.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    due = date.fromisoformat(loan.due) + timedelta(days=config.LOAN_DAYS)
    loan.due = due.isoformat()
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans due before the day on, earliest due first.

    Return a list of (loan, days_late) pairs.
    """
    late = []
    for loan in LOANS:
        days = (on - date.fromisoformat(loan.due)).days
        if days > 0:
            late.append((loan, days))
    late.sort(key=lambda pair: date.fromisoformat(pair[0].due))
    return late


@dataclass
class Hold:
    book_id: int
    member_id: int


HOLDS = []
STORES.append(HOLDS)


def holds_on(book_id):
    """The queue of holds on a book, the oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def count_holds(member_id):
    """How many holds the member has now."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def fine_for(due, returned):
    """The fine in cents for a book due on the day due (YYYY-MM-DD) and returned
    on the day returned (a date): FINE_PER_DAY for each day after the due day,
    at most MAX_FINE. 0 when it is not late."""
    days = (returned - date.fromisoformat(due)).days
    if days <= 0:
        return 0
    return min(days * config.FINE_PER_DAY, config.MAX_FINE)


def members_owing():
    """The members who owe more than 0, the most owed first, equal ones by id."""
    owing = [m for m in MEMBERS if m.owes > 0]
    return sorted(owing, key=lambda m: (-m.owes, m.id))


def take_payment(member, amount):
    """Take amount cents off what the member owes. Raise ValueError when the
    amount is not a whole number of 1 or more, or is more than is owed."""
    if type(amount) is not int or amount < 1:
        raise ValueError("amount must be a whole number above 0")
    if amount > member.owes:
        raise ValueError("that is more than the member owes")
    member.owes -= amount
    return member


def find_hold(book_id, member_id):
    """The hold of this member on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def add_hold(book_id, member_id):
    """Put the member in the queue for the book and return the hold."""
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold


def end_hold(book_id, member_id):
    """Remove the hold of this member on this book and return it, or None when there is none."""
    hold = find_hold(book_id, member_id)
    if hold is not None:
        HOLDS.remove(hold)
    return hold


@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def add_rating(book_id, stars):
    """Record one rating of a book and return it."""
    rating = Rating(book_id, stars)
    RATINGS.append(rating)
    return rating


def book_rating(book_id):
    """The average stars of a book rounded to one decimal (None without
    ratings), and how many ratings the book got."""
    stars = [r.stars for r in RATINGS if r.book_id == book_id]
    if not stars:
        return None, 0
    average = Decimal(sum(stars)) / Decimal(len(stars))
    rounded = average.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return float(rounded), len(stars)
