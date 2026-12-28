"""Data classes and the in-memory stores."""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from shelf import config

# Every store. reset() empties them all.
STORES = []

# The number the next log entry gets. Clearing the log does not start it
# again, so a number is never used twice; reset() does.
NEXT_LOG_NUMBER = [1]


def reset():
    """Empty every store. Tests call this first."""
    for store in STORES:
        store.clear()
    NEXT_LOG_NUMBER[0] = 1


@dataclass
class Book:
    id: int
    title: str
    author: str
    isbn: str | None
    reference: bool = False
    tags: list = field(default_factory=list)


BOOKS = []
STORES.append(BOOKS)


def normalize_tags(tags):
    """Check a list of tags and return it stripped, lower case, without repeats."""
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    words = []
    for tag in tags:
        word = tag.strip().lower()
        if (not word or len(word) > config.MAX_TAG_LENGTH
                or any(c.isspace() for c in word)):
            raise ValueError("tags must be a list of words")
        if word not in words:
            words.append(word)
    if len(words) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return words


def normalize_isbn(isbn):
    if isbn is None:
        return None
    return isbn.replace("-", "").replace(" ", "")


def add_book(title, author, isbn=None, tags=None):
    """Add a book and return it. tags is a list of words, or None for none."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    isbn = normalize_isbn(isbn)
    if isbn is not None and (not isbn.isdigit() or len(isbn) not in config.ISBN_LENGTHS):
        raise ValueError("that is not an isbn")
    if isbn is not None and find_isbn(isbn) is not None:
        raise ValueError("the isbn is taken")
    words = normalize_tags([] if tags is None else tags)
    book = Book(len(BOOKS) + 1, title, author, isbn, tags=words)
    BOOKS.append(book)
    write_log("books", "added book %d" % book.id)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def set_reference(book_id, reference=True):
    """Set whether a book stays in the library and return it."""
    book = find_book(book_id)
    if book is None:
        raise ValueError("no such book")
    if reference and find_loan(book_id) is not None:
        raise ValueError("the book is out")
    if reference and not book.reference:
        if sum(b.reference for b in BOOKS) >= config.MAX_REFERENCE_BOOKS:
            raise ValueError("too many reference books")
    book.reference = reference
    return book

def books_with_tag(tag):
    """The books that have this tag, ignoring case."""
    tag = tag.lower()
    return [b for b in BOOKS if tag in b.tags]


def tag_counts():
    """[(tag, number of books)] for every tag in use: most used first, then by name."""
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def find_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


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
    write_log("members", "added member %d" % member.id)
    return member


def valid_stars(value):
    """True when value is a whole number from 1 to config.MAX_STARS."""
    return type(value) is int and 1 <= value <= config.MAX_STARS


def add_rating(book_id, stars):
    """Rate a book and return it. Raises ValueError for bad stars, LookupError for no such book."""
    if not valid_stars(stars):
        raise ValueError("stars must be a number from 1 to %d" % config.MAX_STARS)
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    RATINGS.append(Rating(book_id, stars))
    return book


def rating_of(book_id):
    """(average rating rounded to one decimal or None, how many ratings)."""
    stars = [r.stars for r in RATINGS if r.book_id == book_id]
    if not stars:
        return None, 0
    average = Decimal(sum(stars)) / Decimal(len(stars))
    rounded = average.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return float(rounded), len(stars)


def top_books():
    """The config.TOP_COUNT best rated books, highest rating first, equal ones by id."""
    rated = []
    for book in BOOKS:
        rating, _ = rating_of(book.id)
        if rating is not None:
            rated.append((-rating, book.id, book))
    rated.sort(key=lambda item: (item[0], item[1]))
    return [book for _, _, book in rated[:config.TOP_COUNT]]


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


# The ids of the suspended members.
SUSPENDED = []
STORES.append(SUSPENDED)


def is_suspended(member_id):
    """True when the member is suspended."""
    return member_id in SUSPENDED


def set_suspended(member_id, suspended):
    """Suspend or unsuspend a member and return it, or None when there is no such member."""
    member = find_member(member_id)
    if member is None:
        return None
    if suspended and member_id not in SUSPENDED:
        SUSPENDED.append(member_id)
    if not suspended and member_id in SUSPENDED:
        SUSPENDED.remove(member_id)
    return member


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: date
    due: date
    renewals: int = 0


LOANS = []
STORES.append(LOANS)

DATE_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def today():
    """Today's date."""
    return date.today()


def parse_date(text):
    """The date that YYYY-MM-DD text names. ValueError when it is not one."""
    message = "on must be a date, YYYY-MM-DD"
    if not isinstance(text, str) or not DATE_TEXT.fullmatch(text):
        raise ValueError(message)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(message) from None


def count_loans(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def lend(book_id, member_id, lent=None):
    """Lend a book, out from lent (today by default), and return the loan."""
    lent = today() if lent is None else lent
    due = lent + timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent, due)
    LOANS.append(loan)
    write_log("loans", "lent book %d to member %d" % (book_id, member_id))
    return loan


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    write_log("loans", "book %d came back" % book_id)
    return loan


@dataclass
class Hold:
    book_id: int
    member_id: int


# The holds, in the order they were made. Each book's holds are its queue.
HOLDS = []
STORES.append(HOLDS)


def holds_on(book_id):
    """The holds of this book, the oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def hold_position(hold):
    """The place of a hold in its book's queue, 1 being next."""
    return holds_on(hold.book_id).index(hold) + 1


def find_hold(book_id, member_id):
    """The hold of this member on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def count_holds(member_id):
    """How many holds the member has now."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def add_hold(book_id, member_id):
    """Put a member on the queue of a book and return the hold."""
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold


def remove_hold(book_id, member_id):
    """Take a member off the queue of a book. Nothing happens when there is no such hold."""
    hold = find_hold(book_id, member_id)
    if hold is not None:
        HOLDS.remove(hold)
    return hold



def is_out(book_id):
    """True when the book is lent to a member now."""
    return find_loan(book_id) is not None


def select_books(text=None, sort=None, available=None):
    """The books that match, in order.

    text: only books whose title or author contains it, ignoring case.
    sort: "title" or "author", ignoring case, equal ones by id. None: by id.
    available: True for only the books that are not lent, False for only the
    lent ones, None for all.
    """
    books = sorted(BOOKS, key=lambda b: b.id)
    if text is not None:
        needle = text.lower()
        books = [b for b in books
                 if needle in b.title.lower() or needle in b.author.lower()]
    if available is not None:
        books = [b for b in books if (not is_out(b.id)) == available]
    if sort in ("title", "author"):
        books = sorted(books, key=lambda b: (getattr(b, sort).lower(), b.id))
    return books


def authors():
    """(author, number of books) for each author, by name ignoring case.

    The name is spelled as in the author's first book (the lowest id).
    """
    found = {}  # lowercase name -> [name, count]
    for book in sorted(BOOKS, key=lambda b: b.id):
        key = book.author.lower()
        if key not in found:
            found[key] = [book.author, 0]
        found[key][1] += 1
    return [(name, count) for _, (name, count) in sorted(found.items())]


# What each member owes, in cents: {member id: cents}. Only the members who
# owe more than 0 have a key.
OWES = {}
STORES.append(OWES)


def owed(member_id):
    """What the member owes, in cents: 0 when nothing."""
    return OWES.get(member_id, 0)


def add_fine(member_id, cents):
    """The member owes cents more. Nothing is added for 0."""
    if cents > 0:
        OWES[member_id] = owed(member_id) + cents


def fine_for(due, on):
    """The fine in cents for a book due on due and returned on on: a day per late
    day, at most config.MAX_FINE. 0 when it is not late."""
    late_days = (on - due).days
    if late_days <= 0:
        return 0
    return min(late_days * config.FINE_PER_DAY, config.MAX_FINE)


def pay(member_id, amount):
    """Take amount cents off what the member owes and return what is left.

    ValueError when there is no such member, when amount is not a whole number
    above 0, or when amount is more than the member owes.
    """
    if find_member(member_id) is None:
        raise ValueError("no such member")
    if isinstance(amount, float) and amount.is_integer():
        amount = int(amount)
    if isinstance(amount, bool) or not isinstance(amount, int) or amount < 1:
        raise ValueError("amount must be a whole number above 0")
    if amount > owed(member_id):
        raise ValueError("that is more than the member owes")
    left = owed(member_id) - amount
    if left:
        OWES[member_id] = left
    else:
        OWES.pop(member_id, None)
    return left


def fines():
    """(member, cents) for the members who owe more than 0: the most first, equal
    ones by id."""
    owing = [(m, OWES[m.id]) for m in MEMBERS if OWES.get(m.id, 0) > 0]
    return sorted(owing, key=lambda item: (-item[1], item[0].id))


@dataclass
class LogEntry:
    number: int
    kind: str  # "books", "members" or "loans"
    what: str


LOG = []
STORES.append(LOG)
LOG_KINDS = ("books", "members", "loans")


def write_log(kind, what):
    """Add an entry to the log. Only the newest config.LOG_LIMIT are kept."""
    LOG.append(LogEntry(NEXT_LOG_NUMBER[0], kind, what))
    NEXT_LOG_NUMBER[0] += 1
    extra = len(LOG) - config.LOG_LIMIT
    if extra > 0:
        del LOG[:extra]


def log_entries(kind=None):
    """The entries, newest first. kind: only the entries of that kind; None: all."""
    return [e for e in reversed(LOG) if kind is None or e.kind == kind]


def clear_log():
    """Empty the log and return how many entries there were."""
    count = len(LOG)
    LOG.clear()
    return count


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan."""
    loan = find_loan(book_id)
    if loan is None:
        raise ValueError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    loan.due += timedelta(days=config.LOAN_DAYS)
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans whose due day is earlier than on, the earliest due first."""
    late = [l for l in LOANS if l.due < on]
    return sorted(late, key=lambda l: l.due)
