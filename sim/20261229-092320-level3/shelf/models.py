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
    isbn: str = None
    tags: list = field(default_factory=list)


BOOKS = []
STORES.append(BOOKS)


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


def add_book(title, author, isbn=None, tags=None):
    """Add a book and return it. tags is a list of words, or None for no tags."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    isbn = normalize_isbn(isbn)
    if isbn is not None and (not isbn.isdigit() or len(isbn) not in config.ISBN_LENGTHS):
        raise ValueError("that is not an isbn")
    if isbn is not None and any(book.isbn == isbn for book in BOOKS):
        raise ValueError("the isbn is taken")
    words = clean_tags([] if tags is None else tags)
    book = Book(len(BOOKS) + 1, title, author, isbn, words)
    BOOKS.append(book)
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
