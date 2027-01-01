"""Data classes and the in-memory stores."""

from dataclasses import dataclass, field
import re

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
    """Return the tags as a list of words: stripped, lower case, each once.

    Raise ValueError when they are not a list of words, or when there are
    too many different ones.
    """
    if not isinstance(tags, (list, tuple)) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    cleaned = []
    for tag in tags:
        tag = tag.strip().lower()
        if not tag or len(tag) > config.MAX_TAG_LENGTH or any(c.isspace() for c in tag):
            raise ValueError("tags must be a list of words")
        if tag not in cleaned:
            cleaned.append(tag)
    if len(cleaned) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return cleaned


def normalize_isbn(isbn):
    if not isinstance(isbn, str):
        raise ValueError("that is not an isbn")
    value = re.sub(r"[- ]", "", isbn)
    if not value.isdigit() or len(value) not in config.ISBN_LENGTHS:
        raise ValueError("that is not an isbn")
    return value


def add_book(title, author, isbn=None, tags=()):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    tags = clean_tags(tags)
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if find_isbn(isbn) is not None:
            raise ValueError("the isbn is taken")
    book = Book(len(BOOKS) + 1, title, author, isbn=isbn, tags=tags)
    BOOKS.append(book)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def find_isbn(isbn):
    return next((b for b in BOOKS if b.isbn == isbn), None)


def books_with_tag(tag):
    """The books that have this tag, ignoring case."""
    tag = tag.strip().lower()
    return [b for b in BOOKS if tag in b.tags]


def tag_counts():
    """(tag, number of books with it) for every tag in use, most used first."""
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


@dataclass
class Member:
    id: int
    name: str
    suspended: bool = False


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


def set_suspended(member, suspended):
    """Suspend the member, or end the suspension. Return the member."""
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


def count_loans(member_id):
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


def is_out(book_id):
    """True when the book is lent to a member now."""
    return find_loan(book_id) is not None


SORTS = ("title", "author")


def check_sort(sort):
    """Return sort (None, title or author); raise ValueError for another value."""
    if sort is not None and sort not in SORTS:
        raise ValueError("sort must be title or author")
    return sort


def select_books(text="", sort=None, available=None):
    """The books whose title or author contains text (ignoring case).

    sort is None (by id), "title" or "author" (ignoring case, ties by id).
    available is None (all), True (not lent) or False (lent).
    """
    check_sort(sort)
    text = text.lower()
    books = [b for b in BOOKS
             if text in b.title.lower() or text in b.author.lower()]
    if available is not None:
        books = [b for b in books if is_out(b.id) != available]
    if sort == "title":
        books.sort(key=lambda b: (b.title.lower(), b.id))
    elif sort == "author":
        books.sort(key=lambda b: (b.author.lower(), b.id))
    else:
        books.sort(key=lambda b: b.id)
    return books


def authors():
    """One (author, number of books) per author, by name ignoring case."""
    counts = {}
    for book in BOOKS:
        counts[book.author] = counts.get(book.author, 0) + 1
    return sorted(counts.items(), key=lambda item: item[0].lower())


@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def add_rating(book_id, stars):
    """Rate a book with whole stars from 1 to MAX_STARS and return the rating."""
    valid = (
        isinstance(stars, int)
        and not isinstance(stars, bool)
        and 1 <= stars <= config.MAX_STARS
    )
    if not valid:
        raise ValueError("stars must be a number from 1 to %d" % config.MAX_STARS)
    rating = Rating(book_id, stars)
    RATINGS.append(rating)
    return rating


def book_rating(book_id):
    """The book's rating (its stars' average rounded to one decimal, or None)
    and how many ratings it got."""
    stars = [r.stars for r in RATINGS if r.book_id == book_id]
    if not stars:
        return None, 0
    return round(sum(stars) / len(stars), 1), len(stars)
