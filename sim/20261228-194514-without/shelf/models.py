"""Data classes and the in-memory stores."""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from shelf import config

# Every store. reset() empties them all.
STORES = []
_next_log_number = 1


def reset():
    """Empty every store. Tests call this first."""
    for store in STORES:
        store.clear()
    global _next_log_number
    _next_log_number = 1


@dataclass
class LogEntry:
    number: int
    what: str


LOG = []
STORES.append(LOG)


def log(what):
    global _next_log_number
    LOG.append(LogEntry(_next_log_number, what))
    _next_log_number += 1
    del LOG[:-config.LOG_LIMIT]


def list_log(kind=None):
    entries = reversed(LOG)
    if kind == "books":
        entries = (e for e in entries if e.what.startswith("added book"))
    elif kind == "members":
        entries = (e for e in entries if e.what.startswith("added member"))
    elif kind == "loans":
        entries = (e for e in entries if e.what.startswith("lent book") or e.what.startswith("book "))
    return list(entries)


def clear_log():
    count = len(LOG)
    LOG.clear()
    return count


@dataclass
class Book:
    id: int
    title: str
    author: str
    isbn: str | None = None
    tags: list = field(default_factory=list)
    stars: list = field(default_factory=list)

    @property
    def rating(self):
        """The average of the stars, to one decimal; None without any."""
        if not self.stars:
            return None
        return round(sum(self.stars) / len(self.stars), 1)

    @property
    def ratings(self):
        """How many ratings the book got."""
        return len(self.stars)


BOOKS = []
STORES.append(BOOKS)

# Every book id ever given, in order. Its length is the last id given, so an
# id is never given again, even after its book is removed.
BOOK_IDS = []
STORES.append(BOOK_IDS)

# The removed books, the latest removed first. Only config.KEEP_REMOVED are kept.
REMOVED = []
STORES.append(REMOVED)


def normalize_tag(tag):
    """A tag as it is stored and as it is looked up: stripped, lower case."""
    return tag.strip().lower()


def clean_tags(tags):
    """Return the tags made lower case, stripped and without repeats.

    Raise ValueError when tags is not a list of words, or when there are
    more tags than config.MAX_TAGS.
    """
    if not isinstance(tags, (list, tuple)) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    words = []
    for tag in tags:
        word = normalize_tag(tag)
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
    return str(isbn).replace("-", "").replace(" ", "")


def add_book(title, author, isbn=None, tags=()):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    isbn = normalize_isbn(isbn)
    if isbn is not None and (not isbn.isdigit() or len(isbn) not in config.ISBN_LENGTHS):
        raise ValueError("that is not an isbn")
    if isbn is not None and find_isbn(isbn) is not None:
        raise ValueError("the isbn is taken")
    words = clean_tags(tags)
    book = Book(len(BOOK_IDS) + 1, title, author, isbn=isbn, tags=words)
    BOOK_IDS.append(book.id)
    BOOKS.append(book)
    log("added book %d" % book.id)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


UPDATE_FIELDS = ("title", "author", "tags")


def update_book(book, changes):
    """Set the fields in changes (a dict with any of title, author, tags) on the
    book and return it.

    Raise ValueError when there is nothing to change or a value is not allowed;
    then the book is not changed.
    """
    if not changes:
        raise ValueError("nothing to change")
    title = changes.get("title", book.title)
    author = changes.get("author", book.author)
    if not isinstance(title, str) or not isinstance(author, str) or not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    tags = clean_tags(changes["tags"]) if "tags" in changes else book.tags
    book.title, book.author, book.tags = title, author, tags
    return book


def remove_book(book_id):
    """Take the book off the shelf, keep it in the removed books, and return it.

    Raise LookupError when there is no such book, and ValueError when it is out.
    """
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    if is_out(book_id):
        raise ValueError("the book is out")
    BOOKS.remove(book)
    REMOVED.insert(0, book)
    del REMOVED[config.KEEP_REMOVED:]
    return book


def is_stars(value):
    """True when value is a whole number from 1 to config.MAX_STARS."""
    return type(value) is int and 1 <= value <= config.MAX_STARS


def rated_books():
    """The books that have a rating, best first; equal ratings by id."""
    rated = [b for b in BOOKS if b.rating is not None]
    return sorted(rated, key=lambda b: (-b.rating, b.id))


def top_books():
    """The config.TOP_COUNT best rated books."""
    return rated_books()[:config.TOP_COUNT]


# The fields a book can be sorted by.
SORT_FIELDS = ("title", "author")


def select_books(text=None, sort=None, available=None, tag=None):
    """The books that match, in order.

    text: the books whose title or author contains it, ignoring case.
    sort: "title" or "author", ignoring case, equal ones by id. None keeps id order.
    available: True for the books not lent, False for the lent ones, None for all.
    tag: only the books with this tag, ignoring case. None for all.
    Raises ValueError when sort is not a sort field.
    """
    if sort is not None and sort not in SORT_FIELDS:
        raise ValueError("sort must be title or author")
    books = list(BOOKS)
    if text is not None:
        low = text.lower()
        books = [b for b in books if low in b.title.lower() or low in b.author.lower()]
    if tag is not None:
        tag = normalize_tag(tag)
        books = [b for b in books if tag in b.tags]
    if available is not None:
        books = [b for b in books if is_out(b.id) != available]
    if sort is not None:
        books.sort(key=lambda b: (getattr(b, sort).lower(), b.id))
    return books


def authors():
    """The authors, by name ignoring case, as (name, number of books) pairs."""
    groups = {}
    for book in BOOKS:
        key = book.author.lower()
        name, count = groups.get(key, (book.author, 0))
        groups[key] = (name, count + 1)
    return [groups[key] for key in sorted(groups)]


def find_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


def tag_counts():
    """[(tag, number of books)], the most used first, equal numbers by name."""
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


@dataclass
class Member:
    id: int
    name: str
    owes: int = 0  # cents
    email: str = None
    suspended: bool = False


MEMBERS = []
STORES.append(MEMBERS)


def normalize_email(email):
    """Validate and normalize an email address."""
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


def _check_email(email, excluding=None):
    if email is None:
        return None
    email = normalize_email(email)
    if any(m.email == email and m is not excluding for m in MEMBERS):
        raise ValueError("the email is taken")
    return email


def add_member(name, email=None):
    """Add a member and return it."""
    if not name:
        raise ValueError("name is needed")
    if len(name) > config.MAX_NAME_LENGTH:
        raise ValueError("the name is too long")
    email = _check_email(email)
    member = Member(len(MEMBERS) + 1, name, email=email)
    MEMBERS.append(member)
    log("added member %d" % member.id)
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


def set_member_email(member, email):
    member.email = _check_email(email, excluding=member)
    return member

def set_suspended(member_id, suspended):
    """Suspend or unsuspend the member and return them, or None when there is no such member."""
    member = find_member(member_id)
    if member is None:
        return None
    member.suspended = suspended
    return member


def loan_count(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


DATE_MESSAGE = "on must be a date, YYYY-MM-DD"


def parse_day(text):
    """The date that text (YYYY-MM-DD) names. Raise ValueError when it is not one."""
    if not isinstance(text, str) or not DATE_PATTERN.match(text):
        raise ValueError(DATE_MESSAGE)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_MESSAGE) from None


DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}\Z")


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
class Record:
    """A loan made, kept for the history. returned is None while the book is out."""
    book_id: int
    member_id: int
    lent: date
    returned: date | None = None


HISTORY = []
STORES.append(HISTORY)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def is_out(book_id):
    """True when the book is lent out now."""
    return find_loan(book_id) is not None


def lend(book_id, member_id, on=None):
    """Lend a book on the day on (today by default) and return the loan."""
    lent = date.today() if on is None else on
    loan = Loan(book_id, member_id, lent, lent + timedelta(days=config.LOAN_DAYS))
    LOANS.append(loan)
    log("lent book %d to member %d" % (book_id, member_id))
    HISTORY.append(Record(book_id, member_id, lent))
    cancel_hold(book_id, member_id)  # borrowing ends the member's hold on this book
    return loan


def renew(book_id):
    """Move the due day of the book's loan later and return the loan.

    Raise LookupError when the book is not out, and ValueError when the loan
    has no renewals left.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    loan.due = loan.due + timedelta(days=config.LOAN_DAYS)
    loan.renewals += 1
    return loan


def overdue(on=None):
    """The loans whose due day is earlier than on (today by default), the earliest due first.

    Return a list of (loan, days_late) pairs.
    """
    on = date.today() if on is None else on
    late = [l for l in LOANS if l.due < on]
    late.sort(key=lambda l: l.due)
    return [(l, (on - l.due).days) for l in late]


@dataclass
class Hold:
    book_id: int
    member_id: int


HOLDS = []
STORES.append(HOLDS)


def holds_of(book_id):
    """The holds of this book, the oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def first_hold(book_id):
    """The first hold of this book, or None when nobody waits."""
    return next(iter(holds_of(book_id)), None)


def find_hold(book_id, member_id):
    """The member's hold on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def hold_count(member_id):
    """How many holds the member has now."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def add_hold(book_id, member_id):
    """Put the member in the queue for the book. Return the hold and its position (1 is next)."""
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold, len(holds_of(book_id))


def cancel_hold(book_id, member_id):
    """Take the member out of the queue for the book. Return the hold, or None when there is none."""
    hold = find_hold(book_id, member_id)
    if hold is not None:
        HOLDS.remove(hold)
    return hold


def give_back(book_id, on=None):
    """End the book's loan on the day on (today by default) and return the loan."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    log("book %d came back" % book_id)
    returned = date.today() if on is None else on
    for record in reversed(HISTORY):
        if record.book_id == book_id and record.returned is None:
            record.returned = returned
            break
    return loan


def history(member_id=None, book_id=None):
    """The loans made, the latest first, filtered by member and/or book.

    At most config.HISTORY_LIMIT of them are returned.
    """
    records = list(reversed(HISTORY))
    if member_id is not None:
        records = [r for r in records if r.member_id == member_id]
    if book_id is not None:
        records = [r for r in records if r.book_id == book_id]
    return records[:config.HISTORY_LIMIT]


def popular():
    """The books lent most often, as (book_id, times lent) pairs, most first, equal ones by book id.

    At most config.POPULAR_COUNT pairs; only books lent at least once appear.
    """
    counts = {}
    for record in HISTORY:
        counts[record.book_id] = counts.get(record.book_id, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return ranked[:config.POPULAR_COUNT]


def counts():
    """The numbers of books, members, books out now and returns so far, as a tuple."""
    returns = sum(1 for r in HISTORY if r.returned is not None)
    return len(BOOKS), len(MEMBERS), len(LOANS), returns


def fine_for(loan, on):
    """The fine in cents for returning loan on day on: FINE_PER_DAY for each day after
    the due day, at most MAX_FINE, and 0 when not late."""
    late = (on - loan.due).days
    if late <= 0:
        return 0
    return min(late * config.FINE_PER_DAY, config.MAX_FINE)


def return_book(book_id, on=None):
    """Take the book back on the day on (today by default). Add its fine to the
    member's debt and return (loan, fine).

    Raise LookupError when the book is not out.
    """
    on = date.today() if on is None else on
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    fine = fine_for(loan, on)
    give_back(book_id, on)
    member = find_member(loan.member_id)
    member.owes += fine
    return loan, fine


def fines():
    """The members who owe more than 0, the most first, equal ones by id."""
    owing = [m for m in MEMBERS if m.owes > 0]
    owing.sort(key=lambda m: (-m.owes, m.id))
    return owing


def pay(member_id, amount):
    """Take amount cents off the member's debt and return the member.

    Raise LookupError for no such member, and ValueError when amount is not a
    whole number above 0 or is more than the member owes.
    """
    member = find_member(member_id)
    if member is None:
        raise LookupError("no such member")
    if isinstance(amount, float) and amount.is_integer():
        amount = int(amount)
    if isinstance(amount, bool) or not isinstance(amount, int) or amount < 1:
        raise ValueError("amount must be a whole number above 0")
    if amount > member.owes:
        raise ValueError("that is more than the member owes")
    member.owes -= amount
    return member
