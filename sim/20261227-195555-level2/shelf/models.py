"""Data classes and the in-memory stores."""

import datetime
import re
from dataclasses import dataclass, field

from shelf import config

# Every store. reset() empties them all.
STORES = []
_next_log_number = 1


def reset():
    """Empty every store. Tests call this first."""
    global _next_log_number
    for store in STORES:
        store.clear()
    _next_log_number = 1


@dataclass
class Book:
    id: int
    title: str
    author: str
    tags: list = field(default_factory=list)
    reference: bool = False
    isbn: str = None


BOOKS = []
STORES.append(BOOKS)

REFERENCE_BOOKS = []
STORES.append(REFERENCE_BOOKS)

# Every id ever given to a book, so that an id is never given to a second book,
# even after its book is removed.
BOOK_IDS = []
STORES.append(BOOK_IDS)

# The removed books, the latest removed first. Only the latest KEEP_REMOVED are kept.
REMOVED_BOOKS = []
STORES.append(REMOVED_BOOKS)


def clean_tags(tags):
    """Check and normalise a list of tags and return it.

    None means no tags. Each tag is stripped and made lower case, and a tag
    given twice is kept once, in the order first given.
    """
    if tags is None:
        return []
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    found = []
    for given in tags:
        tag = given.strip().lower()
        # One word: not empty, and no white space inside.
        if len(tag.split()) != 1 or len(tag) > config.MAX_TAG_LENGTH:
            raise ValueError("tags must be a list of words")
        if tag not in found:
            found.append(tag)
    if len(found) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return found


def normalize_isbn(isbn):
    if isbn is None:
        return None
    return str(isbn).replace("-", "").replace(" ", "")


def add_book(title, author, isbn=None, tags=None):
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
    tags = clean_tags(tags)
    book = Book(len(BOOK_IDS) + 1, title, author, tags=tags, isbn=isbn)
    BOOK_IDS.append(book.id)
    BOOKS.append(book)
    add_log("added book %d" % book.id)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def update_book(book_id, changes):
    """Change the title, author and/or tags of a book (the keys of changes) and return it.

    Raise LookupError when there is no such book, and ValueError when nothing
    is to change or a new value is not allowed. Nothing changes on an error.
    """
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    if not changes:
        raise ValueError("nothing to change")
    title = changes.get("title", book.title)
    author = changes.get("author", book.author)
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    tags = clean_tags(changes["tags"]) if "tags" in changes else book.tags
    book.title, book.author, book.tags = title, author, tags
    return book


def remove_book(book_id):
    """Take a book off the shelf, keep it in REMOVED_BOOKS, and return it.

    Raise LookupError when there is no such book, and ValueError when it is out.
    """
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    if is_out(book_id):
        raise ValueError("the book is out")
    BOOKS.remove(book)
    if book.reference:
        REFERENCE_BOOKS.remove(book)
    REMOVED_BOOKS.insert(0, book)
    del REMOVED_BOOKS[config.KEEP_REMOVED:]
    return book


def tag_counts():
    """(tag, number of books with it) for each tag in use, most used first, then by name."""
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def find_books(text=None, sort=None, available=None):
    """The books that match, in order.

    text: only books whose title or author contains it, ignoring case.
    sort: "title" or "author", ignoring case, equal ones by id; None keeps id order.
    available: True for the books that are not lent, False for the lent ones.
    """
    books = list(BOOKS)
    if text:
        wanted = text.lower()
        books = [b for b in books
                 if wanted in b.title.lower() or wanted in b.author.lower()]
    if available is not None:
        books = [b for b in books if is_out(b.id) != available]
    if sort == "title":
        books.sort(key=lambda b: (b.title.lower(), b.id))
    elif sort == "author":
        books.sort(key=lambda b: (b.author.lower(), b.id))
    return books


def authors():
    """(author, number of books) for each author, by name ignoring case."""
    names = {}  # lower-case name -> [name as first written, count]
    for book in BOOKS:
        entry = names.setdefault(book.author.lower(), [book.author, 0])
        entry[1] += 1
    return [(name, count) for _, (name, count) in sorted(names.items())]


def set_reference(book_id, reference=True):
    """Make a book reference-only, or make it lendable again."""
    if book_id is None:
        raise ValueError("id is needed")
    book = find_book(book_id)
    if book is None:
        raise ValueError("no such book")
    if reference:
        if find_loan(book_id) is not None:
            raise ValueError("the book is out")
        if not book.reference and len(REFERENCE_BOOKS) >= config.MAX_REFERENCE_BOOKS:
            raise ValueError("too many reference books")
        if not book.reference:
            REFERENCE_BOOKS.append(book)
        book.reference = True
    else:
        if book.reference:
            REFERENCE_BOOKS.remove(book)
        book.reference = False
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
    owes: int = 0  # cents


MEMBERS = []
STORES.append(MEMBERS)


def debtors():
    """The members who owe more than 0, the most first, equal ones by id."""
    return sorted((m for m in MEMBERS if m.owes > 0), key=lambda m: (-m.owes, m.id))


def charge(member_id, amount):
    """Add amount cents to what the member owes. Nothing for 0."""
    member = find_member(member_id)
    if member is not None and amount:
        member.owes += amount


def pay(member_id, amount):
    """Take amount cents off what the member owes and return the member.

    Raise LookupError when there is no such member, and ValueError when the
    amount is not a whole number above 0 or is more than the member owes.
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
    add_log("added member %d" % member.id)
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


DATE_ERROR = "on must be a date, YYYY-MM-DD"
_DATE_SHAPE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_date(text):
    """The date for text YYYY-MM-DD. Raise ValueError when it is not one."""
    if not isinstance(text, str) or not _DATE_SHAPE.fullmatch(text):
        raise ValueError(DATE_ERROR)
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_ERROR) from None


def today():
    """Today's date."""
    return datetime.date.today()


def set_suspended(member, suspended):
    """Suspend the member, or end the suspension. Return the member."""
    member.suspended = suspended
    return member


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str = ""
    due: str = ""
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


@dataclass
class HistoryEntry:
    book_id: int
    member_id: int
    lent: str
    returned: str = None


# Every loan ever made, the earliest first. Only the returned day is changed later.
HISTORY = []
STORES.append(HISTORY)


@dataclass
class LogEntry:
    number: int
    what: str


LOGS = []
STORES.append(LOGS)


def add_log(what):
    """Record an event, retaining only the configured newest entries."""
    global _next_log_number
    LOGS.append(LogEntry(_next_log_number, what))
    _next_log_number += 1
    del LOGS[:-config.LOG_LIMIT]


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def is_out(book_id):
    """True when the book is lent now."""
    return find_loan(book_id) is not None


def loans_of(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id, lent=None):
    """Lend a book on the date lent (today when None) and return the loan."""
    lent = lent or today()
    due = lent + datetime.timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent.isoformat(), due.isoformat(), 0)
    LOANS.append(loan)
    HISTORY.append(HistoryEntry(book_id, member_id, lent.isoformat()))
    add_log("lent book %d to member %d" % (book_id, member_id))
    return loan


def give_back(book_id, returned=None):
    """End the book's loan on the date returned (today when None) and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    returned = returned if returned is not None else today()
    entry = next((h for h in reversed(HISTORY)
                  if h.book_id == book_id and h.returned is None), None)
    if entry is not None:
        entry.returned = returned.isoformat()
    add_log("book %d came back" % book_id)
    return loan


@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def add_rating(book_id, stars):
    """Rate a book (the caller checks that it exists) and return the rating."""
    if isinstance(stars, bool) or not isinstance(stars, int) or not 1 <= stars <= config.MAX_STARS:
        raise ValueError("stars must be a number from 1 to %d" % config.MAX_STARS)
    rating = Rating(book_id, stars)
    RATINGS.append(rating)
    return rating


def rating_of(book_id):
    """(rating, count): the average of the stars rounded to one decimal (None
    without any ratings), and how many ratings the book got."""
    stars = [r.stars for r in RATINGS if r.book_id == book_id]
    if not stars:
        return None, 0
    return round(sum(stars) / len(stars), 1), len(stars)


def top_rated():
    """The best rated books, the highest rating first, equal ones by id.
    There are config.TOP_COUNT of them at most."""
    rated = []
    for book in BOOKS:
        rating, _ = rating_of(book.id)
        if rating is not None:
            rated.append((-rating, book.id, book))
    rated.sort(key=lambda item: item[:2])
    return [book for _, _, book in rated[:config.TOP_COUNT]]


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
    due = parse_date(loan.due) + datetime.timedelta(days=config.LOAN_DAYS)
    loan.due = due.isoformat()
    loan.renewals += 1
    return loan


def fine_for(due, on):
    """The fine in cents for returning on day on a loan due on day due.

    FINE_PER_DAY for each day after the due day, at most MAX_FINE; 0 when not late.
    """
    days = (on - due).days
    if days <= 0:
        return 0
    return min(days * config.FINE_PER_DAY, config.MAX_FINE)


def overdue(on):
    """The loans whose due day is earlier than on, earliest due first.

    Return a list of (loan, days_late) pairs.
    """
    late = []
    for loan in LOANS:
        days = (on - parse_date(loan.due)).days
        if days > 0:
            late.append((loan, days))
    late.sort(key=lambda pair: parse_date(pair[0].due))
    return late


@dataclass
class Hold:
    book_id: int
    member_id: int


HOLDS = []
STORES.append(HOLDS)


def holds_for(book_id):
    """The holds of the book, the first in the queue first."""
    return [h for h in HOLDS if h.book_id == book_id]


def holds_of(member_id):
    """How many holds the member has now."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def find_hold(book_id, member_id):
    """The member's hold on the book, or None."""
    return next((h for h in HOLDS
                 if h.book_id == book_id and h.member_id == member_id), None)


def hold_position(book_id, member_id):
    """1 for the next in the queue, and so on. None when there is no such hold."""
    for position, hold in enumerate(holds_for(book_id), start=1):
        if hold.member_id == member_id:
            return position
    return None


def add_hold(book_id, member_id):
    """Put the member at the end of the book's queue and return the hold."""
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold


def cancel_hold(book_id, member_id):
    """Remove the member's hold on the book, if there is one, and return it or None."""
    hold = find_hold(book_id, member_id)
    if hold is not None:
        HOLDS.remove(hold)
    return hold


# Loan history and statistics.


def history(member_id=None, book_id=None):
    """The loans made, the latest first, only those of the member and book given.

    At most HISTORY_LIMIT entries.
    """
    found = [h for h in reversed(HISTORY)
             if (member_id is None or h.member_id == member_id)
             and (book_id is None or h.book_id == book_id)]
    return found[:config.HISTORY_LIMIT]


def returns_count():
    """How many loans have been returned so far."""
    return sum(1 for h in HISTORY if h.returned is not None)


def popular():
    """The (book id, loans made) pairs of the books lent most often, at most POPULAR_COUNT.

    Only books lent at least once. Most loans first, equal ones by book id.
    """
    counts = {}
    for h in HISTORY:
        counts[h.book_id] = counts.get(h.book_id, 0) + 1
    ranked = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    return ranked[:config.POPULAR_COUNT]

