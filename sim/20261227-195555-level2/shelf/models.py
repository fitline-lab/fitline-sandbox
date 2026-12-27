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
    isbn: str = None


BOOKS = []
STORES.append(BOOKS)


def normalize_isbn(isbn):
    if isbn is None:
        return None
    return str(isbn).replace("-", "").replace(" ", "")


def add_book(title, author, isbn=None):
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
    book = Book(len(BOOKS) + 1, title, author, isbn)
    BOOKS.append(book)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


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


def find_isbn(isbn):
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


def is_out(book_id):
    """True when the book is lent now."""
    return find_loan(book_id) is not None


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
