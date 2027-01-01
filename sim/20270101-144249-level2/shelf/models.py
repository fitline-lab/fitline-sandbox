"""Data classes and the in-memory stores."""

import re
from dataclasses import dataclass
from datetime import date, timedelta

from shelf import config

# Every store. reset() empties them all.
STORES = []


def reset():
    """Empty every store. Tests call this first."""
    global _last_log_number
    for store in STORES:
        store.clear()
    _last_log_number = 0


@dataclass
class Book:
    id: int
    title: str
    author: str
    isbn: str = None
    reference: bool = False
    tags: list = None


BOOKS = []
STORES.append(BOOKS)

# One id for each book ever added, so an id is never given to a second book.
BOOK_IDS_USED = []
STORES.append(BOOK_IDS_USED)

# The books taken off the shelf, the latest removed first.
REMOVED_BOOKS = []
STORES.append(REMOVED_BOOKS)


def normalize_isbn(isbn):
    if not isinstance(isbn, str):
        return None
    value = re.sub(r"[-\s]", "", isbn)
    if not value.isdigit() or len(value) not in config.ISBN_LENGTHS:
        return None
    return value


def add_book(title, author, isbn=None, tags=None):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if isbn is None:
            raise ValueError("that is not an isbn")
        if any(book.isbn == isbn for book in BOOKS):
            raise ValueError("the isbn is taken")
    kept = clean_tags(tags)
    book = Book(len(BOOK_IDS_USED) + 1, title, author, isbn, tags=kept)
    BOOK_IDS_USED.append(book.id)
    BOOKS.append(book)
    add_log("books", "added book %d" % book.id)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


# The fields update_book changes.
BOOK_CHANGES = ("title", "author", "tags")


def update_book(book_id, changes):
    """Change the title, author and/or tags of the book from the dict changes, and return it.

    Only the keys in BOOK_CHANGES count. LookupError for no such book, ValueError
    for nothing to change or a bad value. Nothing is changed when it raises.
    """
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    given = {key: value for key, value in changes.items() if key in BOOK_CHANGES}
    if not given:
        raise ValueError("nothing to change")
    title = given.get("title", book.title)
    author = given.get("author", book.author)
    if not isinstance(title, str) or not isinstance(author, str) or not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    tags = clean_tags(given["tags"]) if "tags" in given else None
    book.title = title
    book.author = author
    if tags is not None:
        book.tags = tags
    return book


def remove_book(book_id):
    """Take the book off the shelf, keep it among the removed books, and return it.

    LookupError for no such book, ValueError when the book is out.
    """
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    if is_out(book):
        raise ValueError("the book is out")
    BOOKS.remove(book)
    REMOVED_BOOKS.insert(0, book)
    del REMOVED_BOOKS[config.KEEP_REMOVED:]
    return book


def find_book_by_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


def set_reference(book, reference=True):
    """Mark a book as reference-only, or make it lendable again."""
    if reference and not book.reference:
        if sum(b.reference for b in BOOKS) >= config.MAX_REFERENCE_BOOKS:
            raise ValueError("too many reference books")
        book.reference = True
    else:
        book.reference = bool(reference)
    return book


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
    if (len(email) > config.MAX_EMAIL_LENGTH or email.count("@") != 1 or
            any(char.isspace() for char in email) or
            not all(email.split("@"))):
        raise ValueError("that is not an email address")
    return email


def find_member_by_email(email):
    email = email.strip().lower()
    return next((m for m in MEMBERS if m.email == email), None)


def add_member(name, email=None):
    """Add a member and return it."""
    if not name:
        raise ValueError("name is needed")
    if len(name) > config.MAX_NAME_LENGTH:
        raise ValueError("the name is too long")
    if email is not None:
        email = normalize_email(email)
        if find_member_by_email(email):
            raise ValueError("the email is taken")
    member = Member(len(MEMBERS) + 1, name, email=email)
    MEMBERS.append(member)
    add_log("members", "added member %d" % member.id)
    return member


def is_out(book):
    """True when the book is lent to a member."""
    return find_loan(book.id) is not None


# The values find_books accepts for sort.
SORTS = ("title", "author")


def find_books(text=None, sort=None, available=None):
    """The books that match, in order.

    text: only books whose title or author contains it, ignoring case.
    sort: "title" or "author", ignoring case, equal ones by id. None keeps id order.
    available: True for books that are not lent, False for lent ones, None for all.
    """
    if sort is not None and sort not in SORTS:
        raise ValueError("sort must be title or author")
    books = list(BOOKS)
    if text is not None:
        needle = text.casefold()
        books = [
            b for b in books
            if needle in b.title.casefold() or needle in b.author.casefold()
        ]
    if available is not None:
        out_ids = {loan.book_id for loan in LOANS}
        books = [b for b in books if (b.id not in out_ids) == available]
    if sort is not None:
        books.sort(key=lambda b: (getattr(b, sort).casefold(), b.id))
    return books


def authors():
    """Each author with the number of their books: [(author, count)], by name ignoring case."""
    counts = {}
    for book in BOOKS:
        counts[book.author] = counts.get(book.author, 0) + 1
    return sorted(counts.items(), key=lambda pair: (pair[0].casefold(), pair[0]))


def set_member_email(member, email):
    email = normalize_email(email)
    existing = find_member_by_email(email)
    if existing is not None and existing is not member:
        raise ValueError("the email is taken")
    member.email = email
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


def set_suspended(member_id, suspended=True):
    """Suspend or unsuspend the member and return them, or None when there is no such member."""
    member = find_member(member_id)
    if member is not None:
        member.suspended = bool(suspended)
    return member


def count_loans(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id and l.returned is None)


DATE_ON_ERROR = "on must be a date, YYYY-MM-DD"
_DAY_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_day(text):
    """The date for text YYYY-MM-DD. Raise ValueError when it is not one."""
    if not isinstance(text, str) or not _DAY_TEXT.fullmatch(text):
        raise ValueError(DATE_ON_ERROR)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_ON_ERROR)


def today_text():
    """Today as YYYY-MM-DD."""
    return date.today().isoformat()


class NotOut(Exception):
    """The book is not out, so it cannot be renewed."""


class NoRenewalsLeft(Exception):
    """The loan has used all its renewals."""


@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def rate_book(book_id, stars):
    """Rate a book and return it. LookupError for no such book, ValueError for bad stars."""
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    valid = isinstance(stars, int) and not isinstance(stars, bool)
    if not valid or not 1 <= stars <= config.MAX_STARS:
        raise ValueError("stars must be a number from 1 to %d" % config.MAX_STARS)
    RATINGS.append(Rating(book_id, stars))
    return book


def rating_of(book_id):
    """The average of the book's stars rounded to one decimal, or None without any."""
    stars = [r.stars for r in RATINGS if r.book_id == book_id]
    if not stars:
        return None
    return round(sum(stars) / len(stars), 1)


def rating_count(book_id):
    """How many ratings the book got."""
    return sum(1 for r in RATINGS if r.book_id == book_id)


def top_books(count):
    """The count best rated books, the highest rating first, equal ones by id."""
    rated = []
    for book in BOOKS:
        rating = rating_of(book.id)
        if rating is not None:
            rated.append((rating, book))
    rated.sort(key=lambda pair: (-pair[0], pair[1].id))
    return [book for _, book in rated[:count]]


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str
    due: str
    renewals: int = 0
    returned: str = None


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id and l.returned is None), None)


def lend(book_id, member_id, on=None):
    """Lend a book on the day on (YYYY-MM-DD, today by default); return the loan.
    The member's hold on the book, if any, ends."""
    lent = on or today_text()
    due = parse_day(lent) + timedelta(days=config.LOAN_DAYS)
    loan = Loan(book_id, member_id, lent, due.isoformat())
    LOANS.append(loan)
    add_log("loans", "lent book %d to member %d" % (book_id, member_id))
    remove_hold(book_id, member_id)
    return loan


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    loan.returned = today_text()
    add_log("loans", "book %d came back" % loan.book_id)
    return loan


def fine_for(due, on):
    """The fine in cents for a book due on the day due (YYYY-MM-DD) and returned on the day on (a date)."""
    late = (on - parse_day(due)).days
    if late <= 0:
        return 0
    return min(late * config.FINE_PER_DAY, config.MAX_FINE)


def fines():
    """The members who owe more than 0, the most first, equal ones by id."""
    owing = [m for m in MEMBERS if m.owes > 0]
    return sorted(owing, key=lambda m: (-m.owes, m.id))


def pay(member_id, amount):
    """Take amount cents (a whole number above 0) off the member's debt and return the member.

    LookupError for no such member, ValueError for a bad amount or one above what is owed.
    """
    member = find_member(member_id)
    if member is None:
        raise LookupError("no such member")
    valid = isinstance(amount, int) and not isinstance(amount, bool) and amount >= 1
    if not valid:
        raise ValueError("amount must be a whole number above 0")
    if amount > member.owes:
        raise ValueError("that is more than the member owes")
    member.owes -= amount
    return member


@dataclass
class LogEntry:
    number: int
    kind: str  # "books", "members" or "loans"
    what: str


# The log, oldest first. Only the newest config.LOG_LIMIT entries are kept.
LOG = []
STORES.append(LOG)
LOG_KINDS = ("books", "members", "loans")
_last_log_number = 0


def add_log(kind, what):
    """Write an entry at the end of the log, and drop the oldest past config.LOG_LIMIT."""
    global _last_log_number
    _last_log_number += 1
    LOG.append(LogEntry(_last_log_number, kind, what))
    excess = len(LOG) - config.LOG_LIMIT
    if excess > 0:
        del LOG[:excess]


def log_entries(kind=None):
    """The entries, newest first, of one kind or of all kinds. ValueError for another kind."""
    if kind is not None and kind not in LOG_KINDS:
        raise ValueError("kind must be books, members or loans")
    return [e for e in reversed(LOG) if kind is None or e.kind == kind]


def clear_log():
    """Empty the log and return how many entries it had. Numbers go on."""
    count = len(LOG)
    LOG.clear()
    return count


@dataclass
class Hold:
    book_id: int
    member_id: int


# The holds, in the order they were made: the queue of each book, oldest first.
HOLDS = []
STORES.append(HOLDS)


def holds_of(book_id):
    """The queue of holds on this book, the oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def find_hold(book_id, member_id):
    """The member's hold on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def count_holds(member_id):
    """How many holds the member has now."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def queue_position(book_id, member_id):
    """The place of the member in the queue for the book, 1 being next."""
    queue = holds_of(book_id)
    return [h.member_id for h in queue].index(member_id) + 1


def add_hold(book_id, member_id):
    """Put the member at the end of the queue for the book and return the hold."""
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold


def remove_hold(book_id, member_id):
    """Take the member's hold on the book out of the queue and return it, or None."""
    hold = find_hold(book_id, member_id)
    if hold is not None:
        HOLDS.remove(hold)
    return hold


def clean_tags(tags):
    """The tags as a book keeps them: stripped, lower case, each once, in the
    order first given. None means no tags. Raises ValueError."""
    if tags is None:
        return []
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    kept = []
    for raw in tags:
        tag = raw.strip().lower()
        if not tag or len(tag) > config.MAX_TAG_LENGTH or any(c.isspace() for c in tag):
            raise ValueError("tags must be a list of words")
        if tag not in kept:
            kept.append(tag)
    if len(kept) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return kept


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


def history(member_id=None, book_id=None):
    answer = [l for l in LOANS
              if (member_id is None or l.member_id == member_id)
              and (book_id is None or l.book_id == book_id)]
    return list(reversed(answer))[:config.HISTORY_LIMIT]


def loan_count(book_id):
    return sum(1 for loan in LOANS if loan.book_id == book_id)


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan.

    Raise NotOut when the book is not out, NoRenewalsLeft when the loan has
    been renewed MAX_RENEWALS times already.
    """
    loan = find_loan(book_id)
    if loan is None:
        raise NotOut()
    if loan.renewals >= config.MAX_RENEWALS:
        raise NoRenewalsLeft()
    due = parse_day(loan.due) + timedelta(days=config.LOAN_DAYS)
    loan.due = due.isoformat()
    loan.renewals += 1
    return loan


def overdue(on):
    """The loans whose due day is earlier than the date on (a date), earliest due first."""
    late = [l for l in LOANS if parse_day(l.due) < on]
    return sorted(late, key=lambda l: l.due)
