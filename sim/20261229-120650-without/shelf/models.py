"""Data classes and the in-memory stores."""

from dataclasses import dataclass, field

from shelf import config

# Every store. reset() empties them all.
STORES = []


def reset():
    """Empty every store and start the log numbers again. Tests call this first."""
    for store in STORES:
        store.clear()
    _newest_number[0] = 0


@dataclass
class Book:
    id: int
    title: str
    author: str
    tags: list = field(default_factory=list)
    isbn: str | None = None


BOOKS = []
STORES.append(BOOKS)


def normalize_tags(tags):
    """Check a list of tags. Return it stripped, lower case, each tag once."""
    if tags is None:
        return []
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    result = []
    for raw in tags:
        tag = raw.strip().lower()
        if (not tag or len(tag) > config.MAX_TAG_LENGTH
                or any(c.isspace() for c in tag)):
            raise ValueError("tags must be a list of words")
        if tag not in result:
            result.append(tag)
    if len(result) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return result


def normalize_isbn(isbn):
    return "".join(str(isbn).split()).replace("-", "")


def add_book(title, author, isbn=None, tags=None):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    tags = normalize_tags(tags)
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if not isbn.isdigit() or len(isbn) not in config.ISBN_LENGTHS:
            raise ValueError("that is not an isbn")
        if any(book.isbn == isbn for book in BOOKS):
            raise ValueError("the isbn is taken")
    book = Book(len(BOOKS) + 1, title, author, tags=tags, isbn=isbn)
    BOOKS.append(book)
    record("books", "added book %d" % book.id)
    return book


def tag_counts():
    """(tag, books) for each tag in use: most used first, equal counts by name."""
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def find_book_by_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


@dataclass
class Member:
    id: int
    name: str
    email: str = None
    suspended: bool = False


MEMBERS = []
STORES.append(MEMBERS)


def normalize_email(email):
    if not isinstance(email, str):
        raise ValueError("that is not an email address")
    email = email.strip().lower()
    if (len(email) > config.MAX_EMAIL_LENGTH or any(c.isspace() for c in email)
            or email.count("@") != 1 or not all(email.split("@"))):
        raise ValueError("that is not an email address")
    return email


def _unique_email(email, member=None):
    if any(m is not member and m.email == email for m in MEMBERS):
        raise ValueError("the email is taken")


def add_member(name, email=None):
    """Add a member and return it."""
    if not name:
        raise ValueError("name is needed")
    if len(name) > config.MAX_NAME_LENGTH:
        raise ValueError("the name is too long")
    if email is not None:
        email = normalize_email(email)
        _unique_email(email)
    member = Member(len(MEMBERS) + 1, name, email)
    MEMBERS.append(member)
    record("members", "added member %d" % member.id)
    return member


def set_member_email(member, email):
    email = normalize_email(email)
    _unique_email(email, member)
    member.email = email
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


def set_suspended(member_id, suspended=True):
    """Suspend or unsuspend a member and return them, or None when there is no such member."""
    member = find_member(member_id)
    if member is not None:
        member.suspended = bool(suspended)
    return member


@dataclass
class Loan:
    book_id: int
    member_id: int


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def loans_of(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id):
    """Lend a book and return the loan."""
    loan = Loan(book_id, member_id)
    LOANS.append(loan)
    record("loans", "lent book %d to member %d" % (book_id, member_id))
    return loan


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    record("loans", "book %d came back" % book_id)
    return loan


@dataclass
class LogEntry:
    number: int
    kind: str  # "books", "members" or "loans"
    what: str


LOG = []
STORES.append(LOG)
LOG_KINDS = ("books", "members", "loans")
_newest_number = [0]  # the last number handed out; clearing the log does not reset it


def record(kind, what):
    """Write an entry at the end of the log and keep only the newest config.LOG_LIMIT."""
    _newest_number[0] += 1
    LOG.append(LogEntry(_newest_number[0], kind, what))
    excess = len(LOG) - config.LOG_LIMIT
    if excess > 0:
        del LOG[:excess]


def log_entries(kind=None):
    """The log entries, newest first, or only those of one kind. A wrong kind raises ValueError."""
    if kind is None:
        entries = list(LOG)
    elif kind in LOG_KINDS:
        entries = [e for e in LOG if e.kind == kind]
    else:
        raise ValueError("kind must be books, members or loans")
    return list(reversed(entries))


def clear_log():
    """Empty the log and return how many entries there were."""
    count = len(LOG)
    LOG.clear()
    return count
