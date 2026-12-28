"""Data classes and the in-memory stores."""

from dataclasses import dataclass, field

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
    tags: list = field(default_factory=list)


BOOKS = []
STORES.append(BOOKS)


def clean_tags(tags):
    """Check and normalise a list of tags: stripped, lower case, no repeats.

    Return the cleaned list, in the order first given. Raise ValueError when
    the tags are not a list of words or there are too many of them.
    """
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    cleaned = []
    for raw in tags:
        tag = raw.strip().lower()
        if (not tag or len(tag) > config.MAX_TAG_LENGTH
                or any(c.isspace() for c in tag)):
            raise ValueError("tags must be a list of words")
        if tag not in cleaned:
            cleaned.append(tag)
    if len(cleaned) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return cleaned


def add_book(title, author, isbn=None, tags=None):
    """Add a book and return it. isbn is optional; tags is an optional list of words."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if len(isbn) not in config.ISBN_LENGTHS:
            raise ValueError("that is not an isbn")
        if any(book.isbn == isbn for book in BOOKS):
            raise ValueError("the isbn is taken")
    cleaned = clean_tags([] if tags is None else tags)
    book = Book(len(BOOKS) + 1, title, author, isbn=isbn, tags=cleaned)
    BOOKS.append(book)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def books_with_tag(tag):
    """The books that have this tag, ignoring case."""
    wanted = tag.strip().lower()
    return [b for b in BOOKS if wanted in b.tags]


def tag_counts():
    """(tag, number of books with it) for every tag in use.

    The most used come first; equal numbers are ordered by tag name.
    """
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def normalize_isbn(isbn):
    return "".join(str(isbn).split()).replace("-", "")


def find_book_by_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


@dataclass
class Member:
    id: int
    name: str


MEMBERS = []
STORES.append(MEMBERS)


def add_member(name):
    """Add a member and return it."""
    if not name:
        raise ValueError("name is needed")
    if len(name) > config.MAX_NAME_LENGTH:
        raise ValueError("the name is too long")
    member = Member(len(MEMBERS) + 1, name)
    MEMBERS.append(member)
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


@dataclass
class Loan:
    book_id: int
    member_id: int


LOANS = []
STORES.append(LOANS)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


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
