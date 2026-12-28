"""Data classes and the in-memory stores."""

from dataclasses import dataclass

from shelf import config

# Every store. reset() empties them all.
STORES = []


def reset():
    """Empty every store. Tests call this first."""
    for store in STORES:
        store.clear()


# Ratings: one Rating per star given to a book. A book's rating is the
# average of its stars (see book_rating).
@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def rate_book(book_id, stars):
    """Add one rating of stars to a book and return the rating."""
    if find_book(book_id) is None:
        raise LookupError("no such book")
    if not valid_stars(stars):
        raise ValueError("stars must be a number from 1 to %d" % config.MAX_STARS)
    rating = Rating(book_id, int(stars))
    RATINGS.append(rating)
    return rating


def valid_stars(value):
    """True for a whole number from 1 to MAX_STARS (a bool is not one)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return float(value).is_integer() and 1 <= value <= config.MAX_STARS


def rating_count(book):
    """How many ratings the book got."""
    return sum(1 for r in RATINGS if r.book_id == book.id)


def book_rating(book):
    """The average of the book's stars rounded to one decimal, or None."""
    stars = [r.stars for r in RATINGS if r.book_id == book.id]
    if not stars:
        return None
    return round(sum(stars) / len(stars), 1)


def top_books():
    """The best rated books, the highest rating first, equal ones by id."""
    rated = [b for b in BOOKS if book_rating(b) is not None]
    rated.sort(key=lambda b: (-book_rating(b), b.id))
    return rated[:config.TOP_COUNT]


# Search and availability. They read BOOKS and LOANS, defined below.

def search_books(books, text=None, sort=None, available=None):
    """The given books that match, in the order asked for.

    text: only books whose title or author contains it, ignoring case.
    sort: "title" or "author", ignoring case, equal ones by id. None keeps id order.
    available: True for books that are not lent, False for lent ones, None for all.
    """
    books = list(books)
    if text is not None:
        needle = text.casefold()
        books = [b for b in books
                 if needle in b.title.casefold() or needle in b.author.casefold()]
    if available is not None:
        out = {loan.book_id for loan in LOANS}
        books = [b for b in books if (b.id in out) != available]
    if sort == "title":
        books.sort(key=lambda b: (b.title.casefold(), b.id))
    elif sort == "author":
        books.sort(key=lambda b: (b.author.casefold(), b.id))
    return books


def authors():
    """(author, number of books) for each author, by name ignoring case."""
    counts = {}
    for book in BOOKS:
        counts[book.author] = counts.get(book.author, 0) + 1
    return sorted(counts.items(), key=lambda item: item[0].casefold())


def is_out(book_id):
    """True when the book is lent out now."""
    return find_loan(book_id) is not None


@dataclass
class Book:
    id: int
    title: str
    author: str
    isbn: str | None = None


BOOKS = []
STORES.append(BOOKS)


def add_book(title, author, isbn=None):
    """Add a book and return it."""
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
    book = Book(len(BOOKS) + 1, title, author, isbn)
    BOOKS.append(book)
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def normalize_isbn(isbn):
    return "".join(str(isbn).split()).replace("-", "")


def find_book_by_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


@dataclass
class Hold:
    book_id: int
    member_id: int


# The holds of all books. For one book, the list order is the queue, oldest first.
HOLDS = []
STORES.append(HOLDS)


def holds_for(book_id):
    """The queue of holds on this book, the oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def find_hold(book_id, member_id):
    """The member's hold on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def holds_of(member_id):
    """How many holds the member has now."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def position_of(book_id, member_id):
    """The place of the member in the queue of the book, 1 being next."""
    queue = [h.member_id for h in holds_for(book_id)]
    return queue.index(member_id) + 1


def add_hold(book_id, member_id):
    """Put the member at the end of the queue for the book and return the hold."""
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold


def remove_hold(book_id, member_id):
    """Drop the member's hold on the book, if there is one."""
    hold = find_hold(book_id, member_id)
    if hold is not None:
        HOLDS.remove(hold)
    return hold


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
    """Suspend the member, or end the suspension, and return the member."""
    member.suspended = suspended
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
