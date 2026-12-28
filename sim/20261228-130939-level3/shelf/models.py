"""Data classes and the in-memory stores."""

from dataclasses import dataclass, field

from shelf import config

# Every store. reset() empties them all.
STORES = []


_last_book_id = 0


def reset():
    """Empty every store and start the book ids again. Tests call this first."""
    global _last_book_id
    for store in STORES:
        store.clear()
    _last_book_id = 0


@dataclass
class Book:
    id: int
    title: str
    author: str
    reference: bool = False
    isbn: str | None = None
    tags: list = field(default_factory=list)


BOOKS = []
STORES.append(BOOKS)


def clean_tags(tags):
    """Check and clean a list of tags: strip, lower case, drop repeats.

    None means no tags. Return the cleaned list, in the order first given.
    """
    if tags is None:
        return []
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    cleaned = []
    for raw in tags:
        tag = raw.strip().lower()
        if not tag or any(c.isspace() for c in tag) or len(tag) > config.MAX_TAG_LENGTH:
            raise ValueError("tags must be a list of words")
        if tag not in cleaned:
            cleaned.append(tag)
    if len(cleaned) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return cleaned


def normalize_isbn(isbn):
    if isbn is None:
        return None
    return isbn.replace("-", "").replace(" ", "")


def add_book(title, author, isbn=None, tags=None):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    isbn = normalize_isbn(isbn)
    if isbn is not None:
        if not isbn.isdigit() or len(isbn) not in config.ISBN_LENGTHS:
            raise ValueError("that is not an isbn")
        if any(book.isbn == isbn for book in BOOKS):
            raise ValueError("the isbn is taken")
    tags = clean_tags(tags)
    global _last_book_id
    _last_book_id += 1
    book = Book(_last_book_id, title, author, isbn=isbn, tags=tags)
    BOOKS.append(book)
    return book


# Books that were removed, the latest removed first. Only the last KEEP_REMOVED are kept.
REMOVED = []
STORES.append(REMOVED)

UNCHANGED = object()


def change_book(book_id, title=UNCHANGED, author=UNCHANGED, tags=UNCHANGED):
    """Change the given fields of a book and return it. Nothing changes when a check fails."""
    book = find_book(book_id)
    if book is None:
        raise ValueError("no such book")
    if title is UNCHANGED and author is UNCHANGED and tags is UNCHANGED:
        raise ValueError("nothing to change")
    if title is not UNCHANGED:
        if not isinstance(title, str) or not title:
            raise ValueError("title and author are needed")
        if len(title) > config.MAX_TITLE_LENGTH:
            raise ValueError("the title is too long")
    if author is not UNCHANGED and (not isinstance(author, str) or not author):
        raise ValueError("title and author are needed")
    if tags is not UNCHANGED:
        tags = clean_tags(tags)
    if title is not UNCHANGED:
        book.title = title
    if author is not UNCHANGED:
        book.author = author
    if tags is not UNCHANGED:
        book.tags = tags
    return book


def remove_book(book_id):
    """Take a book out of the library, keep it in REMOVED, and return it."""
    book = find_book(book_id)
    if book is None:
        raise ValueError("no such book")
    if is_out(book_id):
        raise ValueError("the book is out")
    BOOKS.remove(book)
    REMOVED.insert(0, book)
    del REMOVED[config.KEEP_REMOVED:]
    return book


def set_reference(book_id, reference=True):
    """Mark a book as reference-only, or make it lendable again."""
    book = find_book(book_id)
    if book is None:
        raise ValueError("no such book")
    if reference and find_loan(book_id) is not None:
        raise ValueError("the book is out")
    if reference and not book.reference:
        if sum(b.reference for b in BOOKS) >= config.MAX_REFERENCE_BOOKS:
            raise ValueError("too many reference books")
    book.reference = reference
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def find_book_by_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


def books_with_tag(tag, books=None):
    """The books, or the given ones, that have this tag, ignoring case."""
    tag = tag.strip().lower()
    books = BOOKS if books is None else books
    return [b for b in books if tag in b.tags]


def tag_counts():
    """Each tag in use with the number of books that have it.

    The most used first; equal numbers by tag name. Return (tag, count) pairs.
    """
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))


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


def count_loans(member_id):
    """How many books the member has out now."""
    return sum(1 for l in LOANS if l.member_id == member_id)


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


SORTS = ("title", "author")


def select_books(books, q=None, sort=None, available=None):
    """The books that match, in order.

    books: the books to choose from, for example list(BOOKS).
    q: text that the title or the author must contain, ignoring case.
    sort: "title" or "author", ignoring case, equal ones by id; None keeps id order.
    available: "yes" for books that are not lent, "no" for lent ones; None for all.
    Raise ValueError when sort or available is not one of the allowed values.
    """
    if sort is not None and sort not in SORTS:
        raise ValueError("sort must be title or author")
    if available not in (None, "yes", "no"):
        raise ValueError("available must be yes or no")
    chosen = sorted(books, key=lambda b: b.id)
    if q is not None:
        needle = q.lower()
        chosen = [b for b in chosen
                  if needle in b.title.lower() or needle in b.author.lower()]
    if available is not None:
        want_out = available == "no"
        chosen = [b for b in chosen if is_out(b.id) == want_out]
    if sort is not None:
        chosen = sorted(chosen, key=lambda b: (getattr(b, sort).lower(), b.id))
    return chosen


def authors():
    """Each author with the number of books, as (author, count), by name ignoring case.

    The name is the spelling of the author's first book.
    """
    counts = {}
    for book in sorted(BOOKS, key=lambda b: b.id):
        key = book.author.lower()
        if key not in counts:
            counts[key] = [book.author, 0]
        counts[key][1] += 1
    return [(name, n) for _, (name, n) in sorted(counts.items())]


def is_out(book_id):
    """True when the book is lent to a member now."""
    return find_loan(book_id) is not None


@dataclass
class Hold:
    book_id: int
    member_id: int


HOLDS = []
STORES.append(HOLDS)


def holds_for(book_id):
    """The queue of holds on this book, the oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def find_hold(book_id, member_id):
    """The member's hold on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def count_holds(member_id):
    """How many holds the member has now, on any book."""
    return sum(1 for h in HOLDS if h.member_id == member_id)


def add_hold(book_id, member_id):
    """Put the member in the queue for the book and return the hold."""
    hold = Hold(book_id, member_id)
    HOLDS.append(hold)
    return hold


def remove_hold(hold):
    """Take a hold out of the queue and return it."""
    HOLDS.remove(hold)
    return hold
