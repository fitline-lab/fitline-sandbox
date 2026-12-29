"""Data classes and the in-memory stores."""

import datetime
import re
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from shelf import config

# Every store. reset() empties them all.
STORES = []


_last_number = 0  # the number of the newest log entry written
_last_book_id = 0  # the largest book id ever given; ids are never given twice


def reset():
    """Empty every store and start the log numbers and book ids again. Tests call this first."""
    global _last_number, _last_book_id
    for store in STORES:
        store.clear()
    _last_number = 0
    _last_book_id = 0


def new_book_id():
    """A book id that no book has had before."""
    global _last_book_id
    _last_book_id = max(_last_book_id, max((b.id for b in BOOKS), default=0)) + 1
    return _last_book_id


@dataclass
class Book:
    id: int
    title: str
    author: str
    reference: bool = False
    isbn: str = None
    tags: list = field(default_factory=list)


BOOKS = []
STORES.append(BOOKS)

REFERENCE_BOOKS = []
STORES.append(REFERENCE_BOOKS)

REMOVED = []  # removed books, the latest removed first
STORES.append(REMOVED)

def normalize_tags(tags):
    """Check a list of tags and return it stripped, lower case, without repeats."""
    bad = ValueError("tags must be a list of words")
    if not isinstance(tags, list):
        raise bad
    result = []
    for tag in tags:
        if not isinstance(tag, str):
            raise bad
        tag = tag.strip().lower()
        if not tag or any(c.isspace() for c in tag):
            raise bad
        if len(tag) > config.MAX_TAG_LENGTH:
            raise bad
        if tag not in result:
            result.append(tag)
    if len(result) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return result


def normalize_isbn(isbn):
    if isbn is None:
        return None
    isbn = "".join(str(isbn).split()).replace("-", "")
    if not isbn.isdigit() or len(isbn) not in config.ISBN_LENGTHS:
        raise ValueError("that is not an isbn")
    return isbn


def find_isbn(isbn):
    try:
        isbn = normalize_isbn(isbn)
    except ValueError:
        return None
    return next((b for b in BOOKS if b.isbn == isbn), None)


def add_book(title, author, isbn=None, tags=[]):
    """Add a book and return it. tags is checked by normalize_tags; it is not changed."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    tags = normalize_tags(tags)
    isbn = normalize_isbn(isbn)
    if isbn is not None and find_isbn(isbn) is not None:
        raise ValueError("the isbn is taken")
    book = Book(new_book_id(), title, author, isbn=isbn, tags=tags)
    BOOKS.append(book)
    write_log("books", "added book %d" % book.id)
    return book


def set_reference(book, reference=True):
    """Make a book reference-only, or make it lendable again."""
    if reference:
        if find_loan(book.id) is not None:
            raise ValueError("the book is out")
        if not book.reference and len(REFERENCE_BOOKS) >= config.MAX_REFERENCE_BOOKS:
            raise ValueError("too many reference books")
        if not book.reference:
            book.reference = True
            REFERENCE_BOOKS.append(book)
    elif book.reference:
        book.reference = False
        REFERENCE_BOOKS.remove(book)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


class NotFound(LookupError):
    """Something that was asked for does not exist."""


@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def valid_stars(value):
    """True for a whole number from 1 to config.MAX_STARS. A bool is not a number here."""
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= config.MAX_STARS


def rate_book(book_id, stars):
    """Add a rating to a book and return the book. Raise NotFound or ValueError."""
    if not valid_stars(stars):
        raise ValueError("stars must be a number from 1 to %d" % config.MAX_STARS)
    book = find_book(book_id)
    if book is None:
        raise NotFound("no such book")
    RATINGS.append(Rating(book.id, stars))
    return book


def rating_of(book):
    """(rating, count): the average of the book's stars rounded to one decimal (None without
    any), and how many ratings the book got."""
    stars = [r.stars for r in RATINGS if r.book_id == book.id]
    if not stars:
        return None, 0
    average = Decimal(sum(stars)) / Decimal(len(stars))
    return float(average.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)), len(stars)


def top_books():
    """The config.TOP_COUNT best rated books, highest rating first, equal ones by id."""
    rated = []
    for book in BOOKS:
        rating, _ = rating_of(book)
        if rating is not None:
            rated.append((rating, book))
    rated.sort(key=lambda pair: (-pair[0], pair[1].id))
    return [book for _, book in rated[:config.TOP_COUNT]]


def books_with_tag(tag):
    """Change the title, author and/or tags of a book and return it.

    changes is a dict holding only the keys to change. Raise ValueError, with
    the messages of POST /books, when a change is not allowed; then nothing changes.
    """
    if not changes:
        raise ValueError("nothing to change")
    title = changes.get("title", book.title)
    author = changes.get("author", book.author)
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    tags = normalize_tags(changes["tags"]) if "tags" in changes else book.tags
    book.title, book.author, book.tags = title, author, tags
    return book


def remove_book(book):
    """Take a book off the shelf and keep it in REMOVED. Raise ValueError when it is out."""
    if find_loan(book.id) is not None:
        raise ValueError("the book is out")
    BOOKS.remove(book)
    if book.reference:
        REFERENCE_BOOKS.remove(book)
    REMOVED.insert(0, book)
    del REMOVED[config.KEEP_REMOVED:]
    return book


def books_with_tag(tag):
    """The books that have this tag, ignoring case."""
    tag = tag.strip().lower()
    return [b for b in BOOKS if tag in b.tags]


def tag_counts():
    """(tag, number of books) for every tag in use, most used first, then by name."""
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))

def book_is_out(book):
    """True when the book is lent now."""
    return find_loan(book.id) is not None


def select_books(text=None, sort=None, available=None):
    """The books that match, in order.

    text: only books whose title or author contains it, ignoring case.
    sort: "title" or "author", ignoring case, equal ones by id. None keeps id order.
    available: True for books that are not lent, False for lent ones, None for both.
    """
    books = list(BOOKS)
    if text is not None:
        needle = text.casefold()
        books = [b for b in books
                 if needle in b.title.casefold() or needle in b.author.casefold()]
    if available is not None:
        books = [b for b in books if book_is_out(b) != available]
    if sort == "title":
        books.sort(key=lambda b: (b.title.casefold(), b.id))
    elif sort == "author":
        books.sort(key=lambda b: (b.author.casefold(), b.id))
    return books


def authors():
    """(author, number of books) for each author, by name ignoring case.

    Names that differ only in case count as one author, shown as spelled
    in the author's first book.
    """
    names = {}
    counts = {}
    for book in BOOKS:
        key = book.author.casefold()
        names.setdefault(key, book.author)
        counts[key] = counts.get(key, 0) + 1
    return [(names[key], counts[key]) for key in sorted(counts)]


def change_book(book, changes):
    """Change the title, author and/or tags of a book and return it.

    changes is a dict holding only the keys to change. Raise ValueError, with
    the messages of POST /books, when a change is not allowed; then nothing changes.
    """
    if not changes:
        raise ValueError("nothing to change")
    title = changes.get("title", book.title)
    author = changes.get("author", book.author)
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    tags = normalize_tags(changes["tags"]) if "tags" in changes else book.tags
    book.title, book.author, book.tags = title, author, tags
    return book


def remove_book(book):
    """Take a book off the shelf and keep it in REMOVED. Raise ValueError when it is out."""
    if find_loan(book.id) is not None:
        raise ValueError("the book is out")
    BOOKS.remove(book)
    if book.reference:
        REFERENCE_BOOKS.remove(book)
    REMOVED.insert(0, book)
    del REMOVED[config.KEEP_REMOVED:]
    return book


def removed_books():
    """The removed books, the latest removed first, at most KEEP_REMOVED of them."""
    return REMOVED[:config.KEEP_REMOVED]


@dataclass
class Member:
    id: int
    name: str
    owes: int = 0  # cents
    suspended: bool = False
    email: str = None


MEMBERS = []
STORES.append(MEMBERS)


def normalize_email(email):
    if not isinstance(email, str):
        raise ValueError("that is not an email address")
    email = email.strip().lower()
    if (len(email) > config.MAX_EMAIL_LENGTH or email.count("@") != 1 or
            any(char.isspace() for char in email)):
        raise ValueError("that is not an email address")
    left, right = email.split("@")
    if not left or not right:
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
    member = Member(len(MEMBERS) + 1, name, email=email)
    MEMBERS.append(member)
    write_log("members", "added member %d" % member.id)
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


DATE_ERROR = "on must be a date, YYYY-MM-DD"
_DATE_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def today():
    """Today's date."""
    return datetime.date.today()


def parse_date(text):
    """The date that text spells as YYYY-MM-DD. Raise ValueError otherwise."""
    if not isinstance(text, str) or not _DATE_TEXT.fullmatch(text):
        raise ValueError(DATE_ERROR)
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_ERROR) from None


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: datetime.date
    due: datetime.date
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


@dataclass
class Entry:
    """One loan made, kept after it ends. returned is None while the book is out."""
    book_id: int
    member_id: int
    lent: datetime.date
    returned: datetime.date = None


HISTORY = []
STORES.append(HISTORY)


def remember_loan(loan):
    """Keep a loan made, so that history shows it after it ends."""
    HISTORY.append(Entry(loan.book_id, loan.member_id, loan.lent))


def remember_return(book_id, returned=None):
    """Set the day the book came back in the history entry of its loan."""
    returned = today() if returned is None else returned
    entry = next(e for e in reversed(HISTORY)
                 if e.book_id == book_id and e.returned is None)
    entry.returned = returned


def history(member_id=None, book_id=None):
    """The loans made, latest first, at most HISTORY_LIMIT of them.

    member_id and book_id, when given, keep only the loans of that member or book.
    """
    entries = [e for e in reversed(HISTORY)
               if (member_id is None or e.member_id == member_id)
               and (book_id is None or e.book_id == book_id)]
    return entries[:config.HISTORY_LIMIT]


def popular():
    """(book, number of loans) for the POPULAR_COUNT books lent most often.

    Only books lent at least once. Most loans first, equal ones by book id.
    """
    counts = {}
    for entry in HISTORY:
        counts[entry.book_id] = counts.get(entry.book_id, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [(find_book(book_id), count)
            for book_id, count in ranked[:config.POPULAR_COUNT]]


def counts():
    """The numbers of books, members, books out now and returns so far."""
    return {
        "books": len(BOOKS),
        "members": len(MEMBERS),
        "loans": len(LOANS),
        "returns": sum(1 for e in HISTORY if e.returned is not None),
    }


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def loans_of(member_id):
    """The loans of this member, in the order they were made."""
    return [l for l in LOANS if l.member_id == member_id]


def lend(book_id, member_id, lent=None):
    """Lend a book from day lent (today by default) and return the loan.

    The member's hold on the book, if any, ends.
    """
    lent = today() if lent is None else lent
    due = lent + datetime.timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent, due)
    LOANS.append(loan)
    HOLDS[:] = [h for h in HOLDS if not (h.book_id == book_id and h.member_id == member_id)]
    write_log("loans", "lent book %d to member %d" % (book_id, member_id))
    return loan


def renew(book_id):
    """Move the due day of the book's loan on by LOAN_DAYS and return the loan.

    Raise LookupError when the book is not out, ValueError when the loan has
    no renewals left.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    loan.due = loan.due + datetime.timedelta(days=config.LOAN_DAYS)
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans whose due day is earlier than on, the earliest due first."""
    late = [l for l in LOANS if l.due < on]
    return sorted(late, key=lambda l: l.due)


def give_back(book_id, on=None):
    """End the book's loan on day on (today by default) and return (loan, fine).

    The fine is FINE_PER_DAY for each day after the due day, at most MAX_FINE,
    and 0 when the book is not late. The member owes the fine.
    """
    on = today() if on is None else on
    loan = find_loan(book_id)
    LOANS.remove(loan)
    write_log("loans", "book %d came back" % book_id)
    late_days = max((on - loan.due).days, 0)
    fine = min(late_days * config.FINE_PER_DAY, config.MAX_FINE)
    if fine:
        find_member(loan.member_id).owes += fine
    return loan, fine


def pay(member_id, amount):
    """Take amount cents off what the member owes and return the member.

    Raise LookupError when there is no such member, ValueError when the amount
    is not a whole number above 0 or is more than the member owes.
    """
    member = find_member(member_id)
    if member is None:
        raise LookupError("no such member")
    if not isinstance(amount, int) or isinstance(amount, bool) or amount < 1:
        raise ValueError("amount must be a whole number above 0")
    if amount > member.owes:
        raise ValueError("that is more than the member owes")
    member.owes -= amount
    return member


def fines():
    """The members who owe something, the most first, equal ones by id."""
    owing = [m for m in MEMBERS if m.owes > 0]
    return sorted(owing, key=lambda m: (-m.owes, m.id))


@dataclass
class Hold:
    book_id: int
    member_id: int


HOLDS = []
STORES.append(HOLDS)


def holds_of(book_id):
    """The queue of holds on this book, the oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def holds_by(member_id):
    """The holds of this member, in the order they were made."""
    return [h for h in HOLDS if h.member_id == member_id]


def hold_position(book_id, member_id):
    """The place of this member in the book's queue (1 is next), or None."""
    for index, hold in enumerate(holds_of(book_id), start=1):
        if hold.member_id == member_id:
            return index
    return None


def place_hold(book_id, member_id):
    """Put a member in the queue for a book and return the hold.

    Raise LookupError for an unknown book or member, ValueError when the hold
    is refused. The messages are the ones POST /holds answers with.
    """
    if find_book(book_id) is None:
        raise LookupError("no such book")
    member = find_member(member_id)
    if member is None:
        raise LookupError("no such member")
    loan = find_loan(book_id)
    queue = holds_of(book_id)
    if loan is None and not queue:
        raise ValueError("the book is available")
    if loan is not None and loan.member_id == member_id:
        raise ValueError("the member has the book")
    if hold_position(book_id, member_id) is not None:
        raise ValueError("already on hold")
    if member.suspended:
        raise ValueError("the member is suspended")
    if len(holds_by(member_id)) >= config.MAX_HOLDS:
        raise ValueError("the member has too many holds")
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold


def cancel_hold(book_id, member_id):
    """Remove a member's hold on a book and return it. Raise LookupError if none."""
    hold = next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)
    if hold is None:
        raise LookupError("no such hold")
    HOLDS.remove(hold)
    return hold


def next_holder(book_id):
    """The member id first in the book's queue, or None."""
    queue = holds_of(book_id)
    return queue[0].member_id if queue else None


# The library's log: what happened, each entry numbered from 1.
LOG_KINDS = ("books", "members", "loans")


@dataclass
class LogEntry:
    number: int
    kind: str
    what: str


LOG = []
STORES.append(LOG)


def trim_log():
    """Drop the oldest entries beyond config.LOG_LIMIT."""
    excess = len(LOG) - config.LOG_LIMIT
    if excess > 0:
        del LOG[:excess]


def write_log(kind, what):
    """Write one entry at the end of the log, numbered one more than the last."""
    global _last_number
    _last_number += 1
    LOG.append(LogEntry(_last_number, kind, what))
    trim_log()


def log_entries(kind=None):
    """The entries of this kind (all when kind is None), the newest first."""
    trim_log()
    return [e for e in reversed(LOG) if kind is None or e.kind == kind]


def clear_log():
    """Empty the log and return how many entries there were. Numbers go on."""
    trim_log()
    count = len(LOG)
    LOG.clear()
    return count
