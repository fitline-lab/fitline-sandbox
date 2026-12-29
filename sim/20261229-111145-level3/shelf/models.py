"""Data classes and the in-memory stores."""

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from shelf import config

# Every store. reset() empties them all.
STORES = []


def reset():
    """Empty every store. Tests call this first."""
    for store in STORES:
        store.clear()


@dataclass
class LogEntry:
    number: int
    kind: str
    what: str


# The log: one entry for each thing done, oldest first in LOG.
LOG_KINDS = ("books", "members", "loans")
LOG = []
STORES.append(LOG)


class Numbers:
    """The last log number handed out. Clearing the log does not reset it."""

    def __init__(self):
        self.last = 0

    def clear(self):
        self.last = 0

    def next(self):
        self.last += 1
        return self.last


LOG_NUMBERS = Numbers()
STORES.append(LOG_NUMBERS)


def record(kind, what):
    """Add an entry to the log and keep only the newest config.LOG_LIMIT entries."""
    LOG.append(LogEntry(LOG_NUMBERS.next(), kind, what))
    excess = len(LOG) - config.LOG_LIMIT
    if excess > 0:
        del LOG[:excess]


def log_entries(kind=None):
    """The log entries, newest first; only those of kind when it is given.

    Raise ValueError for a kind that is not books, members or loans.
    """
    if kind is not None and kind not in LOG_KINDS:
        raise ValueError("kind must be books, members or loans")
    return [e for e in reversed(LOG) if kind is None or e.kind == kind]


def clear_log():
    """Empty the log and return how many entries it had."""
    count = len(LOG)
    LOG.clear()
    return count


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

# Every id ever given to a book, in order. Removed books leave BOOKS, but their
# ids are still here, so an id is never given to a second book.
ISSUED_BOOK_IDS = []
STORES.append(ISSUED_BOOK_IDS)

# The removed books, the latest removed first. Only config.KEEP_REMOVED are kept.
REMOVED_BOOKS = []
STORES.append(REMOVED_BOOKS)

# Marks a part of a book that update_book should leave as it is.
KEEP = object()


def clean_tags(tags):
    """Check a list of tags and return it cleaned: stripped, lower case, each tag once,
    in the order first given."""
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    cleaned = []
    for tag in tags:
        tag = tag.strip().lower()
        if not tag or any(ch.isspace() for ch in tag) or len(tag) > config.MAX_TAG_LENGTH:
            raise ValueError("tags must be a list of words")
        if tag not in cleaned:
            cleaned.append(tag)
    if len(cleaned) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return cleaned


def check_title_author(title, author):
    """Raise ValueError when the title or the author is not usable."""
    if not isinstance(title, str) or not isinstance(author, str) or not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")


def add_book(title, author, isbn=None, tags=None):
    """Add a book and return it."""
    check_title_author(title, author)
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if len(isbn) not in config.ISBN_LENGTHS:
            raise ValueError("that is not an isbn")
        if any(b.isbn == isbn for b in BOOKS):
            raise ValueError("the isbn is taken")
    tags = clean_tags([] if tags is None else tags)
    book_id = len(ISSUED_BOOK_IDS) + 1
    ISSUED_BOOK_IDS.append(book_id)
    book = Book(book_id, title, author, isbn=isbn, tags=tags)
    BOOKS.append(book)
    record("books", "added book %d" % book.id)
    return book


def update_book(book, title=KEEP, author=KEEP, tags=KEEP):
    """Change the parts of a book that are given and return the book.

    A part left out is kept. Raise ValueError and change nothing when a part is bad.
    """
    if title is KEEP and author is KEEP and tags is KEEP:
        raise ValueError("nothing to change")
    new_title = book.title if title is KEEP else title
    new_author = book.author if author is KEEP else author
    check_title_author(new_title, new_author)
    new_tags = book.tags if tags is KEEP else clean_tags(tags)
    book.title, book.author, book.tags = new_title, new_author, new_tags
    return book


def remove_book(book):
    """Take a book out of the library and keep it in the removed books.

    Raise ValueError and change nothing when the book is out.
    """
    if is_out(book.id):
        raise ValueError("the book is out")
    BOOKS.remove(book)
    if book.reference:
        REFERENCE_BOOKS.remove(book)
    REMOVED_BOOKS.insert(0, book)
    del REMOVED_BOOKS[config.KEEP_REMOVED:]
    return book


def removed_books():
    """The removed books, the latest removed first."""
    return list(REMOVED_BOOKS)


def normalize_isbn(isbn):
    return str(isbn).replace("-", "").replace(" ", "")


def find_book_by_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def filter_tag(books, tag):
    """The books, of those given, that have this tag, ignoring case."""
    tag = tag.strip().lower()
    return [b for b in books if tag in b.tags]


def books_with_tag(tag):
    """The books that have this tag, ignoring case."""
    return filter_tag(BOOKS, tag)


def tag_counts():
    """[(tag, number of books)], the most used first, equal numbers by tag name."""
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


REFERENCE_BOOKS = []
STORES.append(REFERENCE_BOOKS)


def set_reference(book, reference=True):
    """Make a book a reference book, or make it lendable again."""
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


def is_out(book_id):
    """True when the book is lent out now."""
    return find_loan(book_id) is not None


def search_books(q=None, sort=None, available=None):
    """The books that match, in order.

    q: the text to find in the title or author, ignoring case.
    sort: "title" or "author", ignoring case, equal ones by id; None keeps id order.
    available: "yes" for books not lent, "no" for lent ones; None for all.
    Raise ValueError for a bad sort or available.
    """
    if sort is not None and sort not in ("title", "author"):
        raise ValueError("sort must be title or author")
    if available is not None and available not in ("yes", "no"):
        raise ValueError("available must be yes or no")
    books = list(BOOKS)
    if q is not None:
        needle = q.casefold()
        books = [b for b in books
                 if needle in b.title.casefold() or needle in b.author.casefold()]
    if available is not None:
        lent = {loan.book_id for loan in LOANS}
        want_lent = available == "no"
        books = [b for b in books if (b.id in lent) == want_lent]
    if sort is None:
        return sorted(books, key=lambda b: b.id)
    return sorted(books, key=lambda b: (getattr(b, sort).casefold(), b.id))


def authors():
    """(author, number of books) for each author, by name ignoring case.

    Authors that differ only in case are one author; the name is the one
    of the earliest book.
    """
    groups = {}
    for book in sorted(BOOKS, key=lambda b: b.id):
        key = book.author.casefold()
        if key not in groups:
            groups[key] = [book.author, 0]
        groups[key][1] += 1
    return [(name, count) for name, count in
            sorted(groups.values(), key=lambda g: g[0].casefold())]


@dataclass
class Member:
    id: int
    name: str
    email: str | None = None
    suspended: bool = False
    owes: int = 0  # cents


MEMBERS = []
STORES.append(MEMBERS)


def normalize_email(email):
    if not isinstance(email, str):
        return None
    email = email.strip().lower()
    if (len(email) > config.MAX_EMAIL_LENGTH or email.count("@") != 1 or
            any(char.isspace() for char in email)):
        return None
    local, domain = email.split("@")
    if not local or not domain:
        return None
    return email


def add_member(name, email=None):
    """Add a member and return it."""
    if not name:
        raise ValueError("name is needed")
    if len(name) > config.MAX_NAME_LENGTH:
        raise ValueError("the name is too long")
    if email is not None:
        email = normalize_email(email)
        if email is None:
            raise ValueError("that is not an email address")
        if any(member.email == email for member in MEMBERS):
            raise ValueError("the email is taken")
    member = Member(len(MEMBERS) + 1, name, email)
    MEMBERS.append(member)
    record("members", "added member %d" % member.id)
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


def set_member_email(member, email):
    email = normalize_email(email)
    if email is None:
        raise ValueError("that is not an email address")
    if any(other is not member and other.email == email for other in MEMBERS):
        raise ValueError("the email is taken")
    member.email = email
    return member
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_date(text):
    """The date for YYYY-MM-DD text. Raise ValueError when it is not one."""
    if not isinstance(text, str) or not DATE_RE.fullmatch(text):
        raise ValueError("on must be a date, YYYY-MM-DD")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError("on must be a date, YYYY-MM-DD") from None


def set_suspended(member_id, suspended):
    """Suspend or unsuspend a member and return the member, or None when there is none."""
    member = find_member(member_id)
    if member is not None:
        member.suspended = suspended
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


@dataclass
class HistoryEntry:
    book_id: int
    member_id: int
    lent: date
    returned: date = None


# Every loan made, oldest first. An entry stays here after its book comes back.
HISTORY = []
STORES.append(HISTORY)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


@dataclass
class Hold:
    book_id: int
    member_id: int


# Holds of a book form a queue: the list keeps them oldest first.
HOLDS = []
STORES.append(HOLDS)


def holds_of(book_id):
    """The holds of this book, the next one first."""
    return [h for h in HOLDS if h.book_id == book_id]


def find_hold(book_id, member_id):
    """The hold of this member on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def count_holds(member_id):
    """How many holds the member has now."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def add_hold(book_id, member_id):
    """Put a member at the end of the queue for a book and return the hold."""
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold


def remove_hold(book_id, member_id):
    """Take a member out of the queue and return the hold, or None when there is none."""
    hold = find_hold(book_id, member_id)
    if hold is not None:
        HOLDS.remove(hold)
    return hold


def count_loans(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id, lent=None):
    """Lend a book and return the loan. lent is the day lent; today by default."""
    lent = lent or date.today()
    due = lent + timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent, due)
    LOANS.append(loan)
    HISTORY.append(HistoryEntry(book_id, member_id, lent))
    record("loans", "lent book %d to member %d" % (book_id, member_id))
    return loan


def give_back(book_id, on=None):
    """End the book's loan and return it. on is the day returned; today by default."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    returned = on or date.today()
    entry = next((e for e in reversed(HISTORY) if e.book_id == book_id and e.returned is None), None)
    if entry is not None:
        entry.returned = returned
    record("loans", "book %d came back" % book_id)
    return loan


@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def is_stars(value):
    """True when value is a whole number from 1 to config.MAX_STARS."""
    return type(value) is int and 1 <= value <= config.MAX_STARS


def add_rating(book_id, stars):
    """Rate a book (the caller checks the stars and the book) and return the rating."""
    rating = Rating(book_id, stars)
    RATINGS.append(rating)
    return rating


def rating_of(book_id):
    """(average rounded to one decimal, count) of a book's ratings; the average is None without any."""
    stars = [r.stars for r in RATINGS if r.book_id == book_id]
    if not stars:
        return None, 0
    return round(sum(stars) / len(stars), 1), len(stars)


def top_books():
    """The best rated books, the highest rating first, equal ones by id."""
    rated = []
    for book in BOOKS:
        rating, _ = rating_of(book.id)
        if rating is not None:
            rated.append((rating, book))
    rated.sort(key=lambda pair: (-pair[0], pair[1].id))
    return [book for _, book in rated[:config.TOP_COUNT]]


def history(member_id=None, book_id=None):
    """The loans made, the latest first, only those of the member and the book given.

    At most config.HISTORY_LIMIT of them.
    """
    entries = [
        e for e in reversed(HISTORY)
        if (member_id is None or e.member_id == member_id)
        and (book_id is None or e.book_id == book_id)
    ]
    return entries[:config.HISTORY_LIMIT]


def book_title(book_id):
    """The title of a book in the library or among the removed ones, or None."""
    book = find_book(book_id) or next((b for b in REMOVED_BOOKS if b.id == book_id), None)
    return book.title if book is not None else None


def popular_books():
    """(book_id, loans) for the config.POPULAR_COUNT books lent most often.

    Only books lent at least once; most first, equal ones by book id.
    """
    counts = {}
    for entry in HISTORY:
        counts[entry.book_id] = counts.get(entry.book_id, 0) + 1
    ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    return ranked[:config.POPULAR_COUNT]


def library_counts():
    """The numbers of books, members, books out now and returns so far."""
    return {
        "books": len(BOOKS),
        "members": len(MEMBERS),
        "loans": len(LOANS),
        "returns": sum(1 for e in HISTORY if e.returned is not None),
    }


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan.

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


def fine_for(loan, on):
    """The fine in cents for returning the loan on the day on: FINE_PER_DAY for each
    day after the due day, at most MAX_FINE; 0 when not late."""
    days = (on - loan.due).days
    if days <= 0:
        return 0
    return min(days * config.FINE_PER_DAY, config.MAX_FINE)


def return_book(book_id, on=None):
    """End the book's loan on the day on (today by default) and charge the member the fine.

    Return (loan, fine). Raise LookupError when the book is not out.
    """
    on = on or date.today()
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    fine = fine_for(loan, on)
    give_back(book_id, on)
    find_member(loan.member_id).owes += fine  # members are never removed
    return loan, fine


def pay(member_id, amount):
    """Take amount cents off what the member owes and return the member.

    Raise LookupError for no such member, and ValueError for an amount that is not
    a whole number above 0 or more than the member owes.
    """
    member = find_member(member_id)
    if member is None:
        raise LookupError("no such member")
    if isinstance(amount, bool) or not isinstance(amount, int) or amount < 1:
        raise ValueError("amount must be a whole number above 0")
    if amount > member.owes:
        raise ValueError("that is more than the member owes")
    member.owes -= amount
    return member


def fines():
    """The members who owe more than 0, the most first, equal ones by id."""
    return sorted((m for m in MEMBERS if m.owes > 0), key=lambda m: (-m.owes, m.id))


def overdue_loans(on=None):
    """The loans whose due day is earlier than on (today by default), earliest due first.

    Return a list of (loan, days_late) pairs.
    """
    on = on or date.today()
    late = sorted((l for l in LOANS if l.due < on), key=lambda l: l.due)
    return [(l, (on - l.due).days) for l in late]
