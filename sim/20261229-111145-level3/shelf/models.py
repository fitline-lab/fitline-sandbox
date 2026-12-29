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
class Book:
    id: int
    title: str
    author: str
    isbn: str = None
    tags: list = field(default_factory=list)


BOOKS = []
STORES.append(BOOKS)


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


def add_book(title, author, isbn=None, tags=None):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if len(isbn) not in config.ISBN_LENGTHS:
            raise ValueError("that is not an isbn")
        if any(b.isbn == isbn for b in BOOKS):
            raise ValueError("the isbn is taken")
    tags = clean_tags([] if tags is None else tags)
    book = Book(len(BOOKS) + 1, title, author, isbn=isbn, tags=tags)
    BOOKS.append(book)
    return book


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
    suspended: bool = False
    email: str = None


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
    return email if local and domain else None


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
    member = Member(len(MEMBERS) + 1, name, False, email)
    MEMBERS.append(member)
    return member


def set_member_email(member, email):
    email = normalize_email(email)
    if email is None:
        raise ValueError("that is not an email address")
    if any(other is not member and other.email == email for other in MEMBERS):
        raise ValueError("the email is taken")
    member.email = email
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_date(text):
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
    lent: date = None
    due: date = None
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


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


@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def is_stars(value):
    return type(value) is int and 1 <= value <= config.MAX_STARS


def add_rating(book_id, stars):
    rating = Rating(book_id, stars)
    RATINGS.append(rating)
    return rating


def rating_of(book_id):
    stars = [r.stars for r in RATINGS if r.book_id == book_id]
    return (None, 0) if not stars else (round(sum(stars) / len(stars), 1), len(stars))


def top_books():
    rated = [(rating_of(b.id)[0], b) for b in BOOKS if rating_of(b.id)[0] is not None]
    return [b for _, b in sorted(rated, key=lambda pair: (-pair[0], pair[1].id))[:config.TOP_COUNT]]


def count_loans(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id, lent=None):
    """Lend a book and return the loan."""
    lent = lent or date.today()
    loan = Loan(book_id, member_id, lent, lent + timedelta(days=config.LOAN_DAYS))
    LOANS.append(loan)
    return loan


def renew(book_id):
    loan = find_loan(book_id)
    if loan is None:
        raise LookupError("the book is not out")
    if loan.renewals >= config.MAX_RENEWALS:
        raise ValueError("no renewals left")
    loan.due += timedelta(days=config.LOAN_DAYS)
    loan.renewals += 1
    return loan


def overdue_loans(on=None):
    on = on or date.today()
    late = sorted((l for l in LOANS if l.due < on), key=lambda l: l.due)
    return [(l, (on - l.due).days) for l in late]


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    return loan
