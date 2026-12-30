"""Data classes and the in-memory stores."""

from dataclasses import dataclass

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
    isbn: str | None = None


BOOKS = []
STORES.append(BOOKS)


def normalize_isbn(isbn):
    if not isinstance(isbn, str):
        raise ValueError("that is not an isbn")
    normalized = isbn.replace("-", "").replace(" ", "")
    if not normalized.isdigit() or len(normalized) not in config.ISBN_LENGTHS:
        raise ValueError("that is not an isbn")
    return normalized


def add_book(title, author, isbn=None):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if any(book.isbn == isbn for book in BOOKS):
            raise ValueError("the isbn is taken")
    book = Book(len(BOOKS) + 1, title, author, isbn)
    BOOKS.append(book)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def find_books(text=None, sort=None, available=None):
    """The books that fit the search, in order.

    text: only books whose title or author contains it, ignoring case.
    sort: "title" or "author", ignoring case, equal ones by id; None keeps id order.
    available: True for the books that are not lent, False for the lent ones.
    Raise ValueError for a bad sort.
    """
    if sort not in (None, "title", "author"):
        raise ValueError("sort must be title or author")
    books = list(BOOKS)
    if text is not None:
        needle = text.lower()
        books = [b for b in books if needle in b.title.lower() or needle in b.author.lower()]
    if available is not None:
        books = [b for b in books if (find_loan(b.id) is None) == available]
    if sort is not None:
        books.sort(key=lambda b: (getattr(b, sort).lower(), b.id))
    return books


def authors():
    """The authors with their number of books, as (author, count), by name ignoring case.

    Authors are told apart ignoring case; the name shown is the one of the lowest-id book.
    """
    found = {}
    for book in BOOKS:
        entry = found.setdefault(book.author.lower(), [book.author, 0])
        entry[1] += 1
    return sorted(((name, count) for name, count in found.values()), key=lambda row: row[0].lower())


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
    if (len(email) > config.MAX_EMAIL_LENGTH or email.count("@") != 1 or
            any(ch.isspace() for ch in email) or
            not all(email.split("@"))):
        raise ValueError("that is not an email address")
    return email


def find_member_by_email(email):
    email = normalize_email(email)
    return next((m for m in MEMBERS if m.email == email), None)


def add_member(name, email=None):
    """Add a member and return it."""
    if not name:
        raise ValueError("name is needed")
    if len(name) > config.MAX_NAME_LENGTH:
        raise ValueError("the name is too long")
    if email is not None:
        email = normalize_email(email)
        if find_member_by_email(email) is not None:
            raise ValueError("the email is taken")
    member = Member(len(MEMBERS) + 1, name, email)
    MEMBERS.append(member)
    return member


def set_member_email(member, email):
    email = normalize_email(email)
    other = find_member_by_email(email)
    if other is not None and other is not member:
        raise ValueError("the email is taken")
    member.email = email
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


def suspend(member_id, flag=True):
    """Set a member's suspension and return the member, or None when there is no such member."""
    member = find_member(member_id)
    if member is not None:
        member.suspended = flag
    return member


@dataclass
class Hold:
    book_id: int
    member_id: int


HOLDS = []
STORES.append(HOLDS)


def holds_for(book_id):
    """The holds on this book, oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def find_hold(book_id, member_id):
    """The hold of this member on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def hold_count(member_id):
    """How many holds the member has now."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def place_hold(book_id, member_id):
    """Add a hold at the end of the queue and return its position (1 is next)."""
    HOLDS.append(Hold(book_id, member_id))
    return len(holds_for(book_id))


def cancel_hold(book_id, member_id):
    """Remove a hold and return it, or None when there is none."""
    hold = find_hold(book_id, member_id)
    if hold is not None:
        HOLDS.remove(hold)
    return hold


@dataclass
class Loan:
    book_id: int
    member_id: int


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def loan_count(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


def lend(book_id, member_id):
    """Lend a book and return the loan."""
    loan = Loan(book_id, member_id)
    LOANS.append(loan)
    return loan


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    return loan
