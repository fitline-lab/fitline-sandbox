"""Data classes and the in-memory stores."""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from shelf import config

# Every store. reset() empties them all.
STORES = []

# The last book id given. A book id is never given twice, even after a removal.
_last_book_id = 0

DATE_ERROR = "on must be a date, YYYY-MM-DD"
_DATE_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def reset():
    """Empty every store. Tests call this first."""
    global _last_book_id, _last_log_number
    for store in STORES:
        store.clear()
    _last_book_id = 0
    _last_log_number = 0


def today():
    """Today's date."""
    return date.today()


def parse_date(text):
    """The date that text (YYYY-MM-DD) names. Raise ValueError when it names none."""
    if not isinstance(text, str) or not _DATE_TEXT.fullmatch(text):
        raise ValueError(DATE_ERROR)
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(DATE_ERROR) from None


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

# The books removed, the latest removed first.
REMOVED = []
STORES.append(REMOVED)


def normalize_isbn(isbn):
    if isbn is None:
        return None
    return str(isbn).replace("-", "").replace(" ", "")


def check_title_author(title, author):
    """Raise ValueError when the title or the author is not right."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")


def normalize_tags(tags):
    if tags is None:
        return []
    if not isinstance(tags, list):
        raise ValueError("tags must be a list of words")
    result = []
    for tag in tags:
        if not isinstance(tag, str):
            raise ValueError("tags must be a list of words")
        tag = tag.strip().lower()
        if not tag or any(char.isspace() for char in tag) or len(tag) > config.MAX_TAG_LENGTH:
            raise ValueError("tags must be a list of words")
        if tag not in result:
            result.append(tag)
    if len(result) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return result


def add_book(title, author, isbn=None, tags=None):
    """Add a book and return it."""
    global _last_book_id
    check_title_author(title, author)
    isbn = normalize_isbn(isbn)
    if isbn is not None:
        if not isbn.isdigit() or len(isbn) not in config.ISBN_LENGTHS:
            raise ValueError("that is not an isbn")
        if find_isbn(isbn) is not None:
            raise ValueError("the isbn is taken")
    tags = normalize_tags(tags)
    _last_book_id += 1
    book = Book(_last_book_id, title, author, isbn=isbn, tags=tags)
    BOOKS.append(book)
    write_log("books", "added book %d" % book.id)
    return book


def update_book(book_id, changes):
    """Change the title, author and/or tags of a book and return it.

    changes: a dict holding any of "title", "author", "tags". Return None when
    there is no such book. Raise ValueError, and change nothing, when a value
    is not right or when changes is empty.
    """
    book = find_book(book_id)
    if book is None:
        return None
    if not any(key in changes for key in ("title", "author", "tags")):
        raise ValueError("nothing to change")
    title = changes.get("title", book.title)
    author = changes.get("author", book.author)
    check_title_author(title, author)
    tags = normalize_tags(changes["tags"]) if "tags" in changes else None
    book.title, book.author = title, author
    if tags is not None:
        book.tags = tags
    return book


def remove_book(book_id):
    """Remove a book that is in and return it. Return None when there is no such book.

    Raise ValueError when the book is out. Keep only the config.KEEP_REMOVED
    latest removed books.
    """
    book = find_book(book_id)
    if book is None:
        return None
    if is_out(book_id):
        raise ValueError("the book is out")
    BOOKS.remove(book)
    REMOVED.insert(0, book)
    del REMOVED[config.KEEP_REMOVED:]
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def reference_books():
    """Return the books kept for reference."""
    return [book for book in BOOKS if book.reference]


def set_reference(book, reference):
    """Mark a book as reference or lendable."""
    book.reference = reference
    return book


def find_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


@dataclass
class Member:
    id: int
    name: str
    email: str = None
    suspended: bool = False
    owes: int = 0  # cents of fines not yet paid


MEMBERS = []
STORES.append(MEMBERS)


def normalize_email(email):
    if not isinstance(email, str):
        raise ValueError("that is not an email address")
    email = email.strip().lower()
    if (len(email) > config.MAX_EMAIL_LENGTH or email.count("@") != 1 or
            any(char.isspace() for char in email) or
            not all(email.split("@"))):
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


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


def set_member_email(member, email):
    email = normalize_email(email)
    if any(other is not member and other.email == email for other in MEMBERS):
        raise ValueError("the email is taken")
    member.email = email


def set_suspended(member, suspended):
    """Suspend or unsuspend the member and return the member."""
    member.suspended = suspended
    return member


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str = ""  # the day lent, YYYY-MM-DD
    due: str = ""  # the day due, YYYY-MM-DD
    renewals: int = 0


LOANS = []
STORES.append(LOANS)

@dataclass
class LoanHistory:
    book_id: int
    member_id: int
    lent: str
    returned: str = None

HISTORY = []
STORES.append(HISTORY)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def count_loans(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id, on=None):
    """Lend a book and return the loan. on is the day lent (YYYY-MM-DD); today by default.

    The member's hold on the book, if any, ends.
    """
    lent = parse_date(on) if on is not None else today()
    due = lent + timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent.isoformat(), due.isoformat(), 0)
    LOANS.append(loan)
    HISTORY.append(LoanHistory(book_id, member_id, loan.lent))
    hold = find_hold(book_id, member_id)
    if hold is not None:
        HOLDS.remove(hold)
    write_log("loans", "lent book %d to member %d" % (book_id, member_id))
    return loan


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan.

    Raise LookupError when the book is not out, ValueError when no renewals are left.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    due = parse_date(loan.due) + timedelta(days=config.LOAN_DAYS)
    loan.due = due.isoformat()
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans whose due day is earlier than on, earliest due first.

    Return a list of (loan, days late) pairs.
    """
    late = []
    for loan in LOANS:
        due = parse_date(loan.due)
        if due < on:
            late.append((loan, (on - due).days))
    late.sort(key=lambda pair: pair[0].due)
    return late


def give_back(book_id, on=None, damage=None):
    """End the book's loan, recording its return date and any damage."""
    loan = find_loan(book_id)
    returned = parse_date(on) if on is not None else today()
    LOANS.remove(loan)
    record = next(h for h in reversed(HISTORY)
                  if h.book_id == book_id and h.returned is None)
    record.returned = returned.isoformat()
    book = find_book(book_id)
    book.damage = damage
    write_log("loans", "book %d came back" % book_id)
    return loan


def fine_for(loan, on):
    """The fine in cents for returning the loan on day on: FINE_PER_DAY for each day
    after the due day, at most MAX_FINE, and 0 when not late."""
    days_late = (on - parse_date(loan.due)).days
    if days_late <= 0:
        return 0
    return min(days_late * config.FINE_PER_DAY, config.MAX_FINE)


def check_amount(amount):
    """The amount as a whole number of cents. Raise ValueError unless it is one of 1 or more."""
    if isinstance(amount, float) and amount.is_integer():
        amount = int(amount)
    if isinstance(amount, bool) or not isinstance(amount, int) or amount < 1:
        raise ValueError("amount must be a whole number above 0")
    return amount


def pay(member, amount):
    """Take amount cents off the member's fines. Raise ValueError when that is more than owed."""
    amount = check_amount(amount)
    if amount > member.owes:
        raise ValueError("that is more than the member owes")
    member.owes -= amount
    return member


def debtors():
    """The members who owe more than 0, the most first, equal ones by id."""
    owing = [m for m in MEMBERS if m.owes > 0]
    return sorted(owing, key=lambda m: (-m.owes, m.id))


@dataclass
class Hold:
    book_id: int
    member_id: int


# Holds of one book form a queue; the oldest comes first in the list.
HOLDS = []
STORES.append(HOLDS)


def holds_for(book_id):
    """The queue of holds on this book, the oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def find_hold(book_id, member_id):
    """The member's hold on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def count_holds(member_id):
    """How many holds the member has now."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def add_hold(book_id, member_id):
    """Put the member at the back of the book's queue and return the hold."""
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold


def remove_hold(hold):
    HOLDS.remove(hold)


class NoSuchBook(ValueError):
    """The book id is not a book."""


@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def check_stars(stars):
    """Raise ValueError unless stars is a whole number from 1 to MAX_STARS."""
    if type(stars) is not int or not 1 <= stars <= config.MAX_STARS:
        raise ValueError("stars must be a number from 1 to %d" % config.MAX_STARS)


def rate(book_id, stars):
    """Rate a book and return the book. Raises NoSuchBook or ValueError."""
    check_stars(stars)
    book = find_book(book_id)
    if book is None:
        raise NoSuchBook("no such book")
    RATINGS.append(Rating(book_id, stars))
    return book


def rating_of(book):
    """The average stars of the book, rounded to one decimal; None without ratings."""
    stars = [r.stars for r in RATINGS if r.book_id == book.id]
    if not stars:
        return None
    average = Decimal(sum(stars)) / Decimal(len(stars))
    return float(average.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def ratings_count(book):
    """How many ratings the book got."""
    return sum(1 for r in RATINGS if r.book_id == book.id)


def top_books():
    """The best rated books, highest rating first, equal ones by id."""
    rated = []
    for book in BOOKS:
        rating = rating_of(book)
        if rating is not None:
            rated.append((rating, book))
    rated.sort(key=lambda pair: (-pair[0], pair[1].id))
    return [book for _, book in rated[:config.TOP_COUNT]]


def is_out(book_id):
    """True when the book is lent to a member now."""
    return find_loan(book_id) is not None


def select_books(text="", sort=None, available=None):
    """The books that match, in the asked order.

    text: only books whose title or author contains it, ignoring case.
    sort: None (by id), "title" or "author" (ignoring case, then by id).
    available: None for all, True for books not lent, False for lent ones.
    """
    if sort not in (None, "title", "author"):
        raise ValueError("sort must be title or author")
    needle = text.casefold()
    books = []
    for book in BOOKS:
        if needle and needle not in book.title.casefold() and needle not in book.author.casefold():
            continue
        if available is not None and is_out(book.id) == available:
            continue
        books.append(book)
    if sort is not None:
        books.sort(key=lambda b: (getattr(b, sort).casefold(), b.id))
    return books


def author_counts():
    """(author, number of books) for each author, by name ignoring case."""
    counts = {}
    for book in BOOKS:
        counts[book.author] = counts.get(book.author, 0) + 1
    return sorted(counts.items(), key=lambda item: (item[0].casefold(), item[0]))


@dataclass
class LogEntry:
    number: int
    kind: str  # "books", "members" or "loans"
    what: str


LOG_KINDS = ("books", "members", "loans")
LOG = []
STORES.append(LOG)
_last_log_number = 0


def write_log(kind, what):
    """Add an entry to the log, keeping only the newest config.LOG_LIMIT."""
    global _last_log_number
    _last_log_number += 1
    LOG.append(LogEntry(_last_log_number, kind, what))
    while len(LOG) > config.LOG_LIMIT:
        del LOG[0]


def log_entries(kind=None):
    """The log entries, newest first; only those of this kind when kind is given."""
    return [e for e in reversed(LOG) if kind is None or e.kind == kind]


def clear_log():
    """Empty the log and return how many entries it had. Numbers go on."""
    count = len(LOG)
    LOG.clear()
    return count
