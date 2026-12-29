"""Data classes and the in-memory stores."""

import datetime
from dataclasses import dataclass, field

from shelf import config

# Every store. reset() empties them all.
STORES = []

# The number of the last log entry written. reset() starts again from 0.
_last_entry_number = 0


def reset():
    """Empty every store. Tests call this first."""
    global _last_entry_number
    for store in STORES:
        store.clear()
    _last_entry_number = 0


@dataclass
class Book:
    id: int
    title: str
    author: str
    isbn: str = None
    damage: str = None
    tags: list = field(default_factory=list)


BOOKS = []
STORES.append(BOOKS)

# Every id ever given to a book, so an id is never given twice, even after a removal.
ISSUED_BOOK_IDS = []
STORES.append(ISSUED_BOOK_IDS)

# The removed books, the latest removed first. Only config.KEEP_REMOVED are kept.
REMOVED_BOOKS = []
STORES.append(REMOVED_BOOKS)


def normalize_isbn(isbn):
    if isbn is None:
        return None
    return isbn.replace("-", "").replace(" ", "")


def normalize_tag(word):
    """A tag as it is compared and stored: stripped and in lower case."""
    return word.strip().lower()


def clean_tags(tags):
    """Check a list of tags and return it normalized, each tag once, in order first given."""
    if not isinstance(tags, list):
        raise ValueError("tags must be a list of words")
    words = []
    for tag in tags:
        if not isinstance(tag, str):
            raise ValueError("tags must be a list of words")
        word = normalize_tag(tag)
        if not word or len(word) > config.MAX_TAG_LENGTH or any(c.isspace() for c in word):
            raise ValueError("tags must be a list of words")
        if word not in words:
            words.append(word)
    if len(words) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return words


def check_title_and_author(title, author):
    """Raise ValueError when a title or author is not usable."""
    if not isinstance(title, str) or not isinstance(author, str) or not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")


def add_book(title, author, isbn=None, tags=None):
    """Add a book and return it. tags is a list of words, or None for no tags."""
    check_title_and_author(title, author)
    isbn = normalize_isbn(isbn)
    if isbn is not None and (not isbn.isdigit() or len(isbn) not in config.ISBN_LENGTHS):
        raise ValueError("that is not an isbn")
    if isbn is not None and any(book.isbn == isbn for book in BOOKS):
        raise ValueError("the isbn is taken")
    words = clean_tags([] if tags is None else tags)
    book_id = len(ISSUED_BOOK_IDS) + 1
    ISSUED_BOOK_IDS.append(book_id)
    book = Book(book_id, title, author, isbn=isbn, tags=words)
    BOOKS.append(book)
    record("books", "added book %d" % book.id)
    return book


def update_book(book, changes):
    """Change the fields in changes ("title", "author", "tags") and return the book.

    Nothing changes when any of them is refused, so the check comes first.
    """
    title = changes.get("title", book.title)
    author = changes.get("author", book.author)
    check_title_and_author(title, author)
    words = clean_tags(changes["tags"]) if "tags" in changes else None
    book.title, book.author = title, author
    if words is not None:
        book.tags = words
    return book


def remove_book(book_id):
    """Take a book off the shelf, keep it as the latest removed, and return it.

    The caller checks first that the book exists and is not out.
    """
    book = find_book(book_id)
    BOOKS.remove(book)
    REMOVED_BOOKS.insert(0, book)
    del REMOVED_BOOKS[config.KEEP_REMOVED:]
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def books_with_tag(word):
    """The books that have this tag, ignoring case."""
    tag = normalize_tag(word)
    return [b for b in BOOKS if tag in b.tags]


def tag_counts():
    """(tag, number of books) for each tag in use: the most used first, equal numbers by name."""
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def whole_number(value, low, high):
    """value as an int from low to high, or None. Booleans and text are not numbers."""
    if isinstance(value, bool):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, int) and low <= value <= high:
        return value
    return None


def stars_of(book_id):
    """The stars the book got, one number per rating."""
    return [r.stars for r in RATINGS if r.book_id == book_id]


def book_rating(book_id):
    """The average of the book's stars rounded to one decimal, or None without ratings."""
    stars = stars_of(book_id)
    if not stars:
        return None
    return round(sum(stars) / len(stars), 1)


def rate_book(book_id, stars):
    """Rate a book and return it. Raise ValueError for bad stars, LookupError for no such book."""
    value = whole_number(stars, 1, config.MAX_STARS)
    if value is None:
        raise ValueError("stars must be a number from 1 to %d" % config.MAX_STARS)
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    RATINGS.append(Rating(book.id, value))
    return book


def top_books():
    """The TOP_COUNT best rated books, the highest rating first, equal ones by id."""
    rated = [(book_rating(b.id), b) for b in BOOKS]
    rated = [(rating, b) for rating, b in rated if rating is not None]
    rated.sort(key=lambda item: (-item[0], item[1].id))
    return [b for _, b in rated[:config.TOP_COUNT]]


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
    email = email.strip().lower()
    if (not email or email.count("@") != 1 or any(c.isspace() for c in email)
            or not all(email.split("@")) or len(email) > config.MAX_EMAIL_LENGTH):
        raise ValueError("that is not an email address")
    return email


def check_email(email, member=None):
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
    if email is not None:
        email = check_email(email)
    member = Member(len(MEMBERS) + 1, name, email)
    MEMBERS.append(member)
    record("members", "added member %d" % member.id)
    return member


def set_member_email(member, email):
    member.email = check_email(email, member)
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


DATE_FORMAT = "%Y-%m-%d"
DATE_MESSAGE = "on must be a date, YYYY-MM-DD"


def parse_date(text):
    """The date for text YYYY-MM-DD, as a datetime.date. ValueError otherwise."""
    if not isinstance(text, str) or len(text) != 10:
        raise ValueError(DATE_MESSAGE)
    try:
        return datetime.datetime.strptime(text, DATE_FORMAT).date()
    except ValueError:
        raise ValueError(DATE_MESSAGE) from None


def format_date(day):
    """The text YYYY-MM-DD for a datetime.date."""
    return day.strftime(DATE_FORMAT)


def today():
    """Today's date as a datetime.date."""
    return datetime.date.today()


def fine_for(due, on):
    """The fine in cents for a book due on the day due (text) and back on the day on (a date).

    One FINE_PER_DAY for each day after the due day, at most MAX_FINE; 0 when not late.
    """
    late = (on - parse_date(due)).days
    if late <= 0:
        return 0
    return min(late * config.FINE_PER_DAY, config.MAX_FINE)


def pay(member, amount):
    """Take amount cents (a whole number above 0) off what the member owes. Return the member.

    ValueError when the amount is bad or more than the member owes.
    """
    if type(amount) is not int or amount < 1:
        raise ValueError("amount must be a whole number above 0")
    if amount > member.owes:
        raise ValueError("that is more than the member owes")
    member.owes -= amount
    return member


def fines():
    """The members who owe something, the most first, equal ones by id."""
    owing = [m for m in MEMBERS if m.owes > 0]
    return sorted(owing, key=lambda m: (-m.owes, m.id))


def set_suspended(member_id, suspended=True):
    """Suspend or unsuspend a member. Return the member, or None when there is no such member."""
    member = find_member(member_id)
    if member is not None:
        member.suspended = bool(suspended)
    return member


@dataclass
class Hold:
    book_id: int
    member_id: int


# Holds in the order they were placed, so each book's holds are its queue, oldest first.
HOLDS = []
STORES.append(HOLDS)


def holds_on(book_id):
    """The queue of holds on this book, the oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def holds_of(member_id):
    """How many holds the member has now."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def find_hold(book_id, member_id):
    """The hold of this member on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def add_hold(book_id, member_id):
    """Put the member in the queue for the book and return the hold."""
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold


def cancel_hold(book_id, member_id):
    """Remove the hold and return it, or None when there is no such hold."""
    hold = find_hold(book_id, member_id)
    if hold is not None:
        HOLDS.remove(hold)
    return hold


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str = ""
    due: str = ""
    renewals: int = 0
    returned: str = None


LOANS = []
STORES.append(LOANS)
HISTORY = []
STORES.append(HISTORY)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def loans_of(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id, on=None):
    """Lend a book and return the loan. on is the day lent (text); today by default.

    The text on must already be a valid date (see parse_date).
    """
    lent = parse_date(on) if on is not None else today()
    due = lent + datetime.timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, format_date(lent), format_date(due), 0)
    LOANS.append(loan)
    HISTORY.append(loan)
    record("loans", "lent book %d to member %d" % (book_id, member_id))
    return loan


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan.

    LookupError when the book is not out; ValueError when no renewals are left.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    due = parse_date(loan.due) + datetime.timedelta(days=config.LOAN_DAYS)
    loan.due = format_date(due)
    loan.renewals += 1
    return loan


def overdue(on=None):
    """The loans whose due day is earlier than on (text; today by default), earliest due first.

    Each is returned as a (loan, days_late) pair.
    """
    day = parse_date(on) if on is not None else today()
    late = []
    for loan in LOANS:
        due = parse_date(loan.due)
        if due < day:
            late.append((loan, (day - due).days))
    late.sort(key=lambda pair: pair[0].due)
    return late


def give_back(book_id, on=None):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    loan.returned = format_date(parse_date(on) if on is not None else today())
    LOANS.remove(loan)
    record("loans", "book %d came back" % book_id)
    return loan


def is_out(book_id):
    """True when the book is lent to a member now."""
    return find_loan(book_id) is not None


def search_books(text=None, sort=None, available=None, tag=None):
    """The books that match, in the order asked for.

    text: only books whose title or author contains it, ignoring case.
    sort: "title" or "author", ignoring case; equal ones by id. None keeps id order.
    available: "yes" for books not lent, "no" for books lent. None for all.
    tag: only books with this tag, ignoring case. None for all.
    Raise ValueError for a bad sort or available.
    """
    if sort not in (None, "title", "author"):
        raise ValueError("sort must be title or author")
    if available not in (None, "yes", "no"):
        raise ValueError("available must be yes or no")
    books = sorted(BOOKS, key=lambda b: b.id)
    if text is not None:
        needle = text.lower()
        books = [b for b in books
                 if needle in b.title.lower() or needle in b.author.lower()]
    if tag is not None:
        wanted = normalize_tag(tag)
        books = [b for b in books if wanted in b.tags]
    if available is not None:
        books = [b for b in books if (not is_out(b.id)) == (available == "yes")]
    if sort is not None:
        books.sort(key=lambda b: (getattr(b, sort).lower(), b.id))
    return books


@dataclass
class Entry:
    number: int
    kind: str  # "books", "members" or "loans"
    what: str


LOG = []
STORES.append(LOG)
LOG_KINDS = ("books", "members", "loans")


def record(kind, what):
    """Write an entry to the log. Keep only the newest config.LOG_LIMIT entries."""
    global _last_entry_number
    _last_entry_number += 1
    LOG.append(Entry(_last_entry_number, kind, what))
    excess = len(LOG) - config.LOG_LIMIT
    if excess > 0:
        del LOG[:excess]


def log_entries(kind=None):
    """The log entries, newest first. kind: "books", "members" or "loans", or None for all.

    Raise ValueError for any other kind.
    """
    if kind is not None and kind not in LOG_KINDS:
        raise ValueError("kind must be books, members or loans")
    return [e for e in reversed(LOG) if kind is None or e.kind == kind]


def clear_log():
    """Empty the log and return how many entries there were. Numbers go on."""
    count = len(LOG)
    LOG.clear()
    return count


def author_counts():
    """[(author, number of books)], one per author, by name ignoring case.

    The name is spelled as the first book by that author spells it.
    """
    names, counts = {}, {}
    for book in sorted(BOOKS, key=lambda b: b.id):
        key = book.author.lower()
        names.setdefault(key, book.author)
        counts[key] = counts.get(key, 0) + 1
    return [(names[key], counts[key]) for key in sorted(counts)]
