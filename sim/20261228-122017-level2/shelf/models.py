"""Data classes and the in-memory stores."""

from dataclasses import dataclass

import datetime
import re

from shelf import config

# Every store. reset() empties them all.
STORES = []

# The number of the last log entry written. It goes on after clear_log().
_last_log_number = 0


def reset():
    """Empty every store and start the log numbers again. Tests call this first."""
    global _last_log_number
    for store in STORES:
        store.clear()
    _last_log_number = 0


# The log: what happened, oldest first in LOG. Only the newest config.LOG_LIMIT
# entries are kept.

LOG_KINDS = ("books", "members", "loans")


@dataclass
class LogEntry:
    number: int
    kind: str
    what: str


LOG = []
STORES.append(LOG)


def write_log(kind, what):
    """Add an entry to the log, dropping the oldest ones past config.LOG_LIMIT."""
    global _last_log_number
    _last_log_number += 1
    LOG.append(LogEntry(_last_log_number, kind, what))
    extra = len(LOG) - config.LOG_LIMIT
    if extra > 0:
        del LOG[:extra]


def log_entries(kind=None):
    """The log entries, newest first; only those of this kind when it is given."""
    return [e for e in reversed(LOG) if kind is None or e.kind == kind]


def clear_log():
    """Empty the log and return how many entries there were."""
    count = len(LOG)
    LOG.clear()
    return count


# Ratings: one Rating per star given to a book. A book's rating is the
# average of its stars (see book_rating).
@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def rate_book(book_id, stars):
    """Add one rating of stars to a book and return the rating."""
    if find_book(book_id) is None:
        raise LookupError("no such book")
    if not valid_stars(stars):
        raise ValueError("stars must be a number from 1 to %d" % config.MAX_STARS)
    rating = Rating(book_id, int(stars))
    RATINGS.append(rating)
    return rating


def valid_stars(value):
    """True for a whole number from 1 to MAX_STARS (a bool is not one)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return float(value).is_integer() and 1 <= value <= config.MAX_STARS


def rating_count(book):
    """How many ratings the book got."""
    return sum(1 for r in RATINGS if r.book_id == book.id)


def book_rating(book):
    """The average of the book's stars rounded to one decimal, or None."""
    stars = [r.stars for r in RATINGS if r.book_id == book.id]
    if not stars:
        return None
    return round(sum(stars) / len(stars), 1)


def top_books():
    """The best rated books, the highest rating first, equal ones by id."""
    rated = [b for b in BOOKS if book_rating(b) is not None]
    rated.sort(key=lambda b: (-book_rating(b), b.id))
    return rated[:config.TOP_COUNT]


# Search and availability. They read BOOKS and LOANS, defined below.

def search_books(books, text=None, sort=None, available=None):
    """The given books that match, in the order asked for.

    text: only books whose title or author contains it, ignoring case.
    sort: "title" or "author", ignoring case, equal ones by id. None keeps id order.
    available: True for books that are not lent, False for lent ones, None for all.
    """
    books = list(books)
    if text is not None:
        needle = text.casefold()
        books = [b for b in books
                 if needle in b.title.casefold() or needle in b.author.casefold()]
    if available is not None:
        out = {loan.book_id for loan in LOANS}
        books = [b for b in books if (b.id in out) != available]
    if sort == "title":
        books.sort(key=lambda b: (b.title.casefold(), b.id))
    elif sort == "author":
        books.sort(key=lambda b: (b.author.casefold(), b.id))
    return books


def authors():
    """(author, number of books) for each author, by name ignoring case."""
    counts = {}
    for book in BOOKS:
        counts[book.author] = counts.get(book.author, 0) + 1
    return sorted(counts.items(), key=lambda item: item[0].casefold())


def is_out(book_id):
    """True when the book is lent out now."""
    return find_loan(book_id) is not None


@dataclass
class Book:
    id: int
    title: str
    author: str
    isbn: str | None = None
    tags: list = None
    damage: str | None = None


BOOKS = []
STORES.append(BOOKS)

# Every id ever given to a book, removed books too, so no id is given twice.
BOOK_IDS = []
STORES.append(BOOK_IDS)

# The removed books, the latest removed last.
REMOVED = []
STORES.append(REMOVED)


def check_title_author(title, author):
    """Raise ValueError when the title or author is missing or the title too long."""
    if not isinstance(title, str) or not isinstance(author, str) or not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")


def clean_tags(tags):
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    result = []
    for tag in tags:
        if not isinstance(tag, str):
            raise ValueError("tags must be a list of words")
        tag = tag.strip().lower()
        if not tag or len(tag) > config.MAX_TAG_LENGTH or any(c.isspace() for c in tag):
            raise ValueError("tags must be a list of words")
        if tag not in result:
            result.append(tag)
    if len(result) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return result


def add_book(title, author, isbn=None, tags=None):
    """Add a book and return it. isbn is optional; tags is an optional list of words."""
    check_title_author(title, author)
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if len(isbn) not in config.ISBN_LENGTHS:
            raise ValueError("that is not an isbn")
        if any(book.isbn == isbn for book in BOOKS):
            raise ValueError("the isbn is taken")
    cleaned = clean_tags([] if tags is None else tags)
    book = Book(len(BOOK_IDS) + 1, title, author, isbn=isbn, tags=cleaned)
    BOOK_IDS.append(book.id)
    BOOKS.append(book)
    write_log("books", "added book %d" % book.id)
    return book


def books_with_tag(tag, books=None):
    wanted = tag.strip().lower()
    return [b for b in (BOOKS if books is None else books) if wanted in (b.tags or [])]


def tag_counts():
    counts = {}
    for book in BOOKS:
        for tag in book.tags or []:
            counts[tag] = counts.get(tag, 0) + 1
    return counts.items()


def set_reference(book, reference=True):
    if reference and sum(1 for b in BOOKS if b.reference) >= config.MAX_REFERENCE_BOOKS:
        raise ValueError("too many reference books")
    if is_out(book.id) and reference:
        raise ValueError("the book is out")
    book.reference = reference
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


BOOK_CHANGES =("title", "author", "tags")


def update_book(book_id, changes):
    """Change the book's title, author and/or tags (the keys of changes) and return it.

    Raise LookupError when there is no such book, and ValueError when changes
    has none of the three or one of them is bad. Nothing changes on an error.
    """
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    if not any(key in changes for key in BOOK_CHANGES):
        raise ValueError("nothing to change")
    title = changes.get("title", book.title)
    author = changes.get("author", book.author)
    check_title_author(title, author)
    tags = clean_tags(changes["tags"]) if "tags" in changes else book.tags
    book.title, book.author, book.tags = title, author, tags
    return book


def remove_book(book_id):
    """Take a book off the shelf, keep it in REMOVED, and return it.

    Raise LookupError when there is no such book, and ValueError when it is out.
    """
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    if is_out(book_id):
        raise ValueError("the book is out")
    BOOKS.remove(book)
    REMOVED.append(book)
    excess = len(REMOVED) - config.KEEP_REMOVED
    if excess > 0:
        del REMOVED[:excess]
    return book


def removed_books():
    """The removed books, the latest removed first, at most KEEP_REMOVED of them."""
    return list(reversed(REMOVED))[:config.KEEP_REMOVED]


def normalize_isbn(isbn):
    return "".join(str(isbn).split()).replace("-", "")


def find_book_by_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


@dataclass
class Hold:
    book_id: int
    member_id: int


# The holds of all books. For one book, the list order is the queue, oldest first.
HOLDS = []
STORES.append(HOLDS)


def holds_for(book_id):
    """The queue of holds on this book, the oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def find_hold(book_id, member_id):
    """The member's hold on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def holds_of(member_id):
    """How many holds the member has now."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def position_of(book_id, member_id):
    """The place of the member in the queue of the book, 1 being next."""
    queue = [h.member_id for h in holds_for(book_id)]
    return queue.index(member_id) + 1


def add_hold(book_id, member_id):
    """Put the member at the end of the queue for the book and return the hold."""
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold


def remove_hold(book_id, member_id):
    """Drop the member's hold on the book, if there is one."""
    hold = find_hold(book_id, member_id)
    if hold is not None:
        HOLDS.remove(hold)
    return hold


@dataclass
class Member:
    id: int
    name: str
    email: str = None
    suspended: bool = False
    owes: int = 0  # cents of late fines not paid yet


MEMBERS = []
STORES.append(MEMBERS)


def normalize_email(email):
    if not isinstance(email, str):
        raise ValueError("that is not an email address")
    email = email.strip().lower()
    if (len(email) > config.MAX_EMAIL_LENGTH or email.count("@") != 1 or
            not email.split("@")[0] or not email.split("@")[1] or
            any(char.isspace() for char in email)):
        raise ValueError("that is not an email address")
    return email


def check_email(email, member=None):
    if email is None:
        return None
    email = normalize_email(email)
    if any(m is not member and m.email == email for m in MEMBERS):
        raise ValueError("the email is taken")
    return email


def add_member(name, email=None):
    """Add a member and return it."""
    if not name:
        raise ValueError("name is needed")
    if len(name) > config.MAX_NAME_LENGTH:
        raise ValueError("the name is too long")
    email = check_email(email)
    member = Member(len(MEMBERS) + 1, name, email)
    MEMBERS.append(member)
    write_log("members", "added member %d" % member.id)
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


DATE_MESSAGE = "on must be a date, YYYY-MM-DD"
DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_date(text):
    """The day that text (YYYY-MM-DD) names. Raise ValueError if it names none."""
    if not isinstance(text, str) or not DATE_PATTERN.fullmatch(text):
        raise ValueError(DATE_MESSAGE)
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_MESSAGE)


def today():
    """Today's day as YYYY-MM-DD text."""
    return datetime.date.today().isoformat()


def set_suspended(member, suspended):
    """Suspend the member, or end the suspension, and return the member."""
    member.suspended = suspended
    return member


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str
    due: str
    renewals: int = 0
    returned: str | None = None


LOANS = []
STORES.append(LOANS)

# Every loan made, in the order made. A loan stays here after it is returned,
# with its returned day set.
HISTORY = []
STORES.append(HISTORY)


REFERENCE_BOOKS = []
STORES.append(REFERENCE_BOOKS)


def set_reference(book, reference=True):
    """Set whether a book stays in the library and return it."""
    if reference:
        if find_loan(book.id) is not None:
            raise ValueError("the book is out")
        if not book.reference and len(REFERENCE_BOOKS) >= config.MAX_REFERENCE_BOOKS:
            raise ValueError("too many reference books")
        if not book.reference:
            REFERENCE_BOOKS.append(book)
    else:
        if book.reference:
            REFERENCE_BOOKS.remove(book)
    return book


def _book_is_reference(book):
    return book in REFERENCE_BOOKS


def _set_book_reference(book, reference):
    if reference:
        if book not in REFERENCE_BOOKS:
            REFERENCE_BOOKS.append(book)
    elif book in REFERENCE_BOOKS:
        REFERENCE_BOOKS.remove(book)


Book.reference = property(_book_is_reference, _set_book_reference)

def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def loan_count(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id):
    """Lend a book today and return the loan."""
    loan = Loan(book_id, member_id, "", "")
    set_lent(loan, today())
    LOANS.append(loan)
    HISTORY.append(loan)
    return loan


def set_lent(loan, on):
    """Set the day a loan was lent and its due day."""
    lent_day = parse_date(on)
    loan.lent = lent_day.isoformat()
    loan.due = (lent_day + datetime.timedelta(days=config.LOAN_DAYS)).isoformat()
    return loan


def give_back(book_id, on=None, damage=None):
    """End the book's loan on the day `on` (a date, default today).

    Add the late fine to the member's debt, record the day returned, and
    optionally mark the book damaged. Return (loan, fine) in cents.
    Raise LookupError when the book is not out, and ValueError when `on` is
    not a date. Nothing changes when either is raised.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    returned = parse_date(today() if on is None else on)
    fine = fine_for(loan, returned)
    loan_member = find_member(loan.member_id)
    if loan_member is not None:
        loan_member.owes += fine
    LOANS.remove(loan)
    loan.returned = returned.isoformat()
    if damage is not None:
        find_book(book_id).damage = damage
    return loan, fine


def fine_for(loan, returned):
    """The fine in cents for returning the loan on the day `returned` (a date).

    FINE_PER_DAY for each day after the due day, at most MAX_FINE; 0 when not late.
    """
    days_late = (returned - parse_date(loan.due)).days
    if days_late <= 0:
        return 0
    return min(days_late * config.FINE_PER_DAY, config.MAX_FINE)


def valid_amount(value):
    """True for a whole number of cents, 1 or more (a bool is not one)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return float(value).is_integer() and value >= 1


def pay(member_id, amount):
    """Take `amount` cents off the member's debt and return the member.

    Raise LookupError when there is no such member, and ValueError when the
    amount is not a whole number above 0 or is more than the member owes.
    """
    member = find_member(member_id)
    if member is None:
        raise LookupError("no such member")
    if not valid_amount(amount):
        raise ValueError("amount must be a whole number above 0")
    if amount > member.owes:
        raise ValueError("that is more than the member owes")
    member.owes -= int(amount)
    return member


def debtors():
    """The members who owe more than 0, the most first, equal ones by id."""
    owing = [m for m in MEMBERS if m.owes > 0]
    owing.sort(key=lambda m: (-m.owes, m.id))
    return owing


def apply_book_damage(book_id, damage=None):
    """Mark a book's damage independently of loan return handling."""
    book = find_book(book_id)
    book.damage = damage
    return book


def renew(book_id):
    """Move the due day later and return the loan."""
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    due_day = parse_date(loan.due) + datetime.timedelta(days=config.LOAN_DAYS)
    loan.due = due_day.isoformat()
    loan.renewals += 1
    return loan


def overdue(on):
    """Return loans overdue on the given date."""
    late = []
    for loan in LOANS:
        due_day = parse_date(loan.due)
        if due_day < on:
            late.append((due_day, loan, (on - due_day).days))
    late.sort(key=lambda item: item[0])
    return [(loan, days) for _, loan, days in late]


def history(member_id=None, book_id=None):
    """The loans made, the latest made first, at most config.HISTORY_LIMIT.

    member_id and book_id, when given, keep only the loans of that member or book.
    """
    made = [l for l in HISTORY
            if (member_id is None or l.member_id == member_id)
            and (book_id is None or l.book_id == book_id)]
    made.reverse()
    return made[:config.HISTORY_LIMIT]


def returns_count():
    """How many books have been returned so far."""
    return sum(1 for l in HISTORY if l.returned is not None)


def popular_books():
    """(book, number of loans) for the books lent most often, most first.

    Equal ones by book id. Only books lent at least once; at most
    config.POPULAR_COUNT of them.
    """
    counts = {}
    for loan in HISTORY:
        counts[loan.book_id] = counts.get(loan.book_id, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [(find_book(book_id), count) for book_id, count in ranked[:config.POPULAR_COUNT]]
