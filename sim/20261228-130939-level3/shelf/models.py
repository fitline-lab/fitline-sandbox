"""Data classes and the in-memory stores."""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from shelf import config

# Every store. reset() empties them all.
STORES = []


_last_book_id = 0


def reset():
    """Empty every store and start the book ids again. Tests call this first."""
    global _last_book_id
    for store in STORES:
        store.clear()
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


def clean_tags(tags):
    """Check and clean a list of tags: strip, lower case, drop repeats.

    None means no tags. Return the cleaned list, in the order first given.
    """
    if tags is None:
        return []
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    cleaned = []
    for raw in tags:
        tag = raw.strip().lower()
        if not tag or any(c.isspace() for c in tag) or len(tag) > config.MAX_TAG_LENGTH:
            raise ValueError("tags must be a list of words")
        if tag not in cleaned:
            cleaned.append(tag)
    if len(cleaned) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return cleaned


def normalize_isbn(isbn):
    if isbn is None:
        return None
    return isbn.replace("-", "").replace(" ", "")


def add_book(title, author, isbn=None, tags=None):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    isbn = normalize_isbn(isbn)
    if isbn is not None:
        if not isbn.isdigit() or len(isbn) not in config.ISBN_LENGTHS:
            raise ValueError("that is not an isbn")
        if any(book.isbn == isbn for book in BOOKS):
            raise ValueError("the isbn is taken")
    tags = clean_tags(tags)
    global _last_book_id
    _last_book_id += 1
    book = Book(_last_book_id, title, author, isbn=isbn, tags=tags)
    BOOKS.append(book)
    return book


# Books that were removed, the latest removed first. Only the last KEEP_REMOVED are kept.
REMOVED = []
STORES.append(REMOVED)

UNCHANGED = object()


def change_book(book_id, title=UNCHANGED, author=UNCHANGED, tags=UNCHANGED):
    """Change the given fields of a book and return it. Nothing changes when a check fails."""
    book = find_book(book_id)
    if book is None:
        raise ValueError("no such book")
    if title is UNCHANGED and author is UNCHANGED and tags is UNCHANGED:
        raise ValueError("nothing to change")
    if title is not UNCHANGED:
        if not isinstance(title, str) or not title:
            raise ValueError("title and author are needed")
        if len(title) > config.MAX_TITLE_LENGTH:
            raise ValueError("the title is too long")
    if author is not UNCHANGED and (not isinstance(author, str) or not author):
        raise ValueError("title and author are needed")
    if tags is not UNCHANGED:
        tags = clean_tags(tags)
    if title is not UNCHANGED:
        book.title = title
    if author is not UNCHANGED:
        book.author = author
    if tags is not UNCHANGED:
        book.tags = tags
    return book


def remove_book(book_id):
    """Take a book out of the library, keep it in REMOVED, and return it."""
    book = find_book(book_id)
    if book is None:
        raise ValueError("no such book")
    if is_out(book_id):
        raise ValueError("the book is out")
    BOOKS.remove(book)
    REMOVED.insert(0, book)
    del REMOVED[config.KEEP_REMOVED:]
    return book


def set_reference(book_id, reference=True):
    """Mark a book as reference-only, or make it lendable again."""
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


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def find_book_by_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


def books_with_tag(tag, books=None):
    """The books, or the given ones, that have this tag, ignoring case."""
    tag = tag.strip().lower()
    books = BOOKS if books is None else books
    return [b for b in books if tag in b.tags]


def tag_counts():
    """Each tag in use with the number of books that have it.

    The most used first; equal numbers by tag name. Return (tag, count) pairs.
    """
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))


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
    if (len(email) > config.MAX_EMAIL_LENGTH or
            email.count("@") != 1 or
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
    return member


def set_member_email(member_id, email):
    member = find_member(member_id)
    if member is None:
        return None
    email = normalize_email(email)
    if any(other.id != member_id and other.email == email for other in MEMBERS):
        raise ValueError("the email is taken")
    member.email = email
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


NOT_A_DATE = "on must be a date, YYYY-MM-DD"
_DATE_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_date(text):
    """The day that YYYY-MM-DD text names. Raise ValueError when it is not one."""
    if not isinstance(text, str) or not _DATE_TEXT.fullmatch(text):
        raise ValueError(NOT_A_DATE)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(NOT_A_DATE) from None


def set_suspended(member, suspended):
    """Suspend the member, or end the suspension, and return the member."""
    member.suspended = suspended
    return member


def count_loans(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


@dataclass
class LogEntry:
    number: int
    what: str


LOGS = []
LOG = LOGS  # Keep the singular name convenient for callers.
STORES.append(LOGS)
_next_log_number = 1


def log(what):
    """Record an event and keep only the newest configured entries."""
    global _next_log_number
    entry = LogEntry(_next_log_number, what)
    _next_log_number += 1
    LOGS.append(entry)
    limit = config.LOG_LIMIT
    if limit <= 0:
        LOGS.clear()
    elif len(LOGS) > limit:
        del LOGS[:-limit]
    return entry


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: date
    due: date
    renewals: int = 0
    returned: date | None = None


LOANS = []
STORES.append(LOANS)

# Every loan made, returned or not, in the order made.
HISTORY = []
STORES.append(HISTORY)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def lend(book_id, member_id, on=None):
    """Lend a book on the day `on` (today by default) and return the loan."""
    lent = date.today() if on is None else on
    loan = Loan(book_id, member_id, lent, lent + timedelta(days=config.LOAN_DAYS))
    LOANS.append(loan)
    HISTORY.append(loan)
    log("lent book %d to member %d" % (book_id, member_id))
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
    loan.due += timedelta(days=config.LOAN_DAYS)
    loan.renewals += 1
    return loan


def overdue(on=None):
    """The loans whose due day is earlier than `on` (today by default), the
    earliest due first, as (loan, days late) pairs."""
    on = date.today() if on is None else on
    late = sorted((l for l in LOANS if l.due < on), key=lambda l: l.due)
    return [(loan, (on - loan.due).days) for loan in late]


def give_back(book_id, on=None):
    """End the book's loan on the day `on` (today by default) and return the loan."""
    loan = find_loan(book_id)
    loan.returned = date.today() if on is None else on
    LOANS.remove(loan)
    log("book %d came back" % book_id)
    return loan


def history(member_id=None, book_id=None):
    """The loans made, the latest made first, for the member and/or book given.

    At most config.HISTORY_LIMIT of them.
    """
    chosen = [l for l in reversed(HISTORY)
              if (member_id is None or l.member_id == member_id)
              and (book_id is None or l.book_id == book_id)]
    return chosen[:max(config.HISTORY_LIMIT, 0)]


def count_returns():
    """How many loans have been returned so far."""
    return sum(1 for l in HISTORY if l.returned is not None)


def popular_books():
    """The books lent most often, as (book, loans) pairs, most first, equal ones by book id.

    Only books lent at least once; at most config.POPULAR_COUNT of them.
    """
    counts = {}
    for loan in HISTORY:
        counts[loan.book_id] = counts.get(loan.book_id, 0) + 1
    ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    return [(find_book(book_id), n)
            for book_id, n in ranked[:max(config.POPULAR_COUNT, 0)]]


def fine_for(loan, on=None):
    """The fine in cents for returning the loan on the day `on` (today by default).

    FINE_PER_DAY for each day after the due day, at most MAX_FINE; 0 when not late.
    """
    on = date.today() if on is None else on
    days = (on - loan.due).days
    if days <= 0:
        return 0
    return min(days * config.FINE_PER_DAY, config.MAX_FINE)


def add_fine(member_id, cents):
    """The member owes this many more cents. Return the member, or None if there is none."""
    member = find_member(member_id)
    if member is not None and cents:
        member.owes += cents
    return member


def pay(member, amount):
    """Take `amount` cents off what the member owes and return the member.

    Raise ValueError when the amount is more than the member owes.
    """
    if amount > member.owes:
        raise ValueError("that is more than the member owes")
    member.owes -= amount
    return member


def debtors():
    """The members who owe more than 0, the most first, equal ones by id."""
    owing = [m for m in MEMBERS if m.owes > 0]
    return sorted(owing, key=lambda m: (-m.owes, m.id))


SORTS = ("title", "author")


def select_books(books, q=None, sort=None, available=None):
    """The books that match, in order.

    books: the books to choose from, for example list(BOOKS).
    q: text that the title or the author must contain, ignoring case.
    sort: "title" or "author", ignoring case, equal ones by id; None keeps id order.
    available: "yes" for books that are not lent, "no" for lent ones; None for all.
    Raise ValueError when sort or available is not one of the allowed values.
    """
    if sort is not None and sort not in SORTS:
        raise ValueError("sort must be title or author")
    if available not in (None, "yes", "no"):
        raise ValueError("available must be yes or no")
    chosen = sorted(books, key=lambda b: b.id)
    if q is not None:
        needle = q.lower()
        chosen = [b for b in chosen
                  if needle in b.title.lower() or needle in b.author.lower()]
    if available is not None:
        want_out = available == "no"
        chosen = [b for b in chosen if is_out(b.id) == want_out]
    if sort is not None:
        chosen = sorted(chosen, key=lambda b: (getattr(b, sort).lower(), b.id))
    return chosen


def authors():
    """Each author with the number of books, as (author, count), by name ignoring case.

    The name is the spelling of the author's first book.
    """
    counts = {}
    for book in sorted(BOOKS, key=lambda b: b.id):
        key = book.author.lower()
        if key not in counts:
            counts[key] = [book.author, 0]
        counts[key][1] += 1
    return [(name, n) for _, (name, n) in sorted(counts.items())]


def is_out(book_id):
    """True when the book is lent to a member now."""
    return find_loan(book_id) is not None


@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def rate_book(book_id, stars):
    """Rate a book and return it. LookupError: no such book. ValueError: bad stars."""
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    if isinstance(stars, float) and stars.is_integer():
        stars = int(stars)
    if type(stars) is not int or not 1 <= stars <= config.MAX_STARS:
        raise ValueError("stars must be a number from 1 to %d" % config.MAX_STARS)
    RATINGS.append(Rating(book_id, stars))
    return book


def rating_of(book_id):
    """(average stars rounded to one decimal or None, how many ratings)."""
    stars = [r.stars for r in RATINGS if r.book_id == book_id]
    if not stars:
        return None, 0
    return round(sum(stars) / len(stars), 1), len(stars)


def top_books(count):
    """The count best rated books, highest rating first, equal ones by id."""
    rated = []
    for book in BOOKS:
        rating = rating_of(book.id)[0]
        if rating is not None:
            rated.append((rating, book))
    rated.sort(key=lambda pair: (-pair[0], pair[1].id))
    return [book for _, book in rated[:count]]


@dataclass
class Hold:
    book_id: int
    member_id: int


HOLDS = []
STORES.append(HOLDS)


def holds_for(book_id):
    """The queue of holds on this book, the oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def find_hold(book_id, member_id):
    """The member's hold on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def count_holds(member_id):
    """How many holds the member has now, on any book."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def add_hold(book_id, member_id):
    """Put the member in the queue for the book and return the hold."""
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold


def remove_hold(hold):
    """Take a hold out of the queue and return it."""
    HOLDS.remove(hold)
    return hold
