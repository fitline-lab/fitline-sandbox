"""Data classes and the in-memory stores."""
import datetime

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
    tags: tuple = ()
    isbn: str = None
    reference: bool = False
    damage: str = None


BOOKS = []
STORES.append(BOOKS)


def add_book(title, author, tags=None):
    """Add a book and return it."""
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    tags = clean_tags(tags)
    book = Book(new_book_id(), title, author)
    book.tags = tags
    BOOKS.append(book)
    note("books", "added book %d" % book.id)
    return book


def clean_tags(tags):
    """The tags as they are kept: lower case, each one once."""
    if tags is None:
        return []
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    kept = []
    for tag in (t.strip().lower() for t in tags):
        if len(tag.split()) != 1 or len(tag) > config.MAX_TAG_LENGTH:
            raise ValueError("tags must be a list of words")
        if tag not in kept:
            kept.append(tag)
    if len(kept) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return kept


def tag_counts():
    """(tag, number of books), the most used first, then by name."""
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


REMOVED = []  # removed books, the latest first
STORES.append(REMOVED)
LAST_BOOK = []  # the highest id ever given
STORES.append(LAST_BOOK)


def new_book_id():
    """An id no book ever had."""
    number = LAST_BOOK.pop() + 1 if LAST_BOOK else 1
    LAST_BOOK.append(number)
    return number


def edit_book(book, changes):
    """Change the title, author or tags of a book: all, or none on an error."""
    if not any(name in changes for name in ("title", "author", "tags")):
        raise ValueError("nothing to change")
    title, author = changes.get("title", book.title), changes.get("author", book.author)
    if not title or not author:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")
    if "tags" in changes:
        book.tags = clean_tags(changes["tags"])
    book.title, book.author = title, author


def remove_book(book_id):
    """Take a book off the shelf and remember it."""
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    if find_loan(book_id) is not None:
        raise ValueError("the book is out")
    BOOKS.remove(book)
    REMOVED.insert(0, book)
    del REMOVED[config.KEEP_REMOVED:]
    return book


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def plain_isbn(text):
    """An ISBN without its hyphens and spaces."""
    return text.replace("-", "").replace(" ", "")


def find_isbn(isbn):
    """The book with this ISBN, or None."""
    return next((b for b in BOOKS if b.isbn == isbn), None)


def clean_isbn(isbn):
    """The ISBN as it is kept."""
    if not isinstance(isbn, str):
        raise ValueError("that is not an isbn")
    isbn = plain_isbn(isbn)
    if not isbn.isdigit() or len(isbn) not in config.ISBN_LENGTHS:
        raise ValueError("that is not an isbn")
    if find_isbn(isbn) is not None:
        raise ValueError("the isbn is taken")
    return isbn
RATINGS = []  # (book_id, stars)
STORES.append(RATINGS)


def rate(book_id, stars):
    """Keep one rating of a book."""
    if find_book(book_id) is None:
        raise LookupError("no such book")
    if type(stars) is not int or not 1 <= stars <= config.MAX_STARS:
        raise ValueError("stars must be a number from 1 to %d" % config.MAX_STARS)
    RATINGS.append((book_id, stars))


def stars_of(book_id):
    return [stars for book, stars in RATINGS if book == book_id]


def rating(book_id):
    """The average of the book's stars, one decimal; None without any."""
    given = stars_of(book_id)
    return round(sum(given) / len(given), 1) if given else None


def top_books():
    """The rated books, the best first."""
    rated = [b for b in BOOKS if rating(b.id) is not None]
    return sorted(rated, key=lambda b: (-rating(b.id), b.id))[:config.TOP_COUNT]
def set_reference(book_id, reference):
    """Say whether a book stays in the library; return the book."""
    book = find_book(book_id)
    if book is None:
        raise LookupError("no such book")
    if reference and not book.reference:
        if find_loan(book_id) is not None:
            raise ValueError("the book is out")
        if sum(1 for b in BOOKS if b.reference) >= config.MAX_REFERENCE_BOOKS:
            raise ValueError("too many reference books")
    book.reference = reference
    return book
def search_books(books, text):
    """The books whose title or author has text in it, ignoring case."""
    text = text.lower()
    return [b for b in books if text in b.title.lower() or text in b.author.lower()]


def sort_books(books, key):
    """Sort by title or author, ignoring case, then by id."""
    return sorted(books, key=lambda b: (getattr(b, key).lower(), b.id))


def author_counts():
    """(author, number of books), by name."""
    counts = {}
    for book in BOOKS:
        counts[book.author] = counts.get(book.author, 0) + 1
    return sorted(counts.items(), key=lambda item: item[0].lower())


@dataclass
class Member:
    id: int
    name: str
    owes: int = 0
    email: str = None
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
    note("members", "added member %d" % member.id)
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


def clean_email(email, member=None):
    """The address as it is kept: lower case, and of one member only."""
    if not isinstance(email, str):
        raise ValueError("that is not an email address")
    email = email.strip().lower()
    name, at, host = email.partition("@")
    if not (name and at and host) or "@" in host or len(email.split()) != 1 or len(email) > config.MAX_EMAIL_LENGTH:
        raise ValueError("that is not an email address")
    if any(m.email == email and m is not member for m in MEMBERS):
        raise ValueError("the email is taken")
    return email
def loans_of(member_id):
    """How many books the member has now."""
    return sum(1 for loan in LOANS if loan.member_id == member_id)


HOLDS = []  # (book_id, member_id), the oldest first
STORES.append(HOLDS)


def holders(book_id):
    """The members who wait for the book, the first first."""
    return [member for book, member in HOLDS if book == book_id]


def next_holder(book_id):
    return next(iter(holders(book_id)), None)


def place_hold(book_id, member_id):
    """Put the member in the book's queue; return the position, from 1."""
    if find_book(book_id) is None:
        raise LookupError("no such book")
    member = find_member(member_id)
    if member is None:
        raise LookupError("no such member")
    loan = find_loan(book_id)
    if loan is None and not holders(book_id):
        raise ValueError("the book is available")
    if loan is not None and loan.member_id == member_id:
        raise ValueError("the member has the book")
    if member_id in holders(book_id):
        raise ValueError("already on hold")
    if member.suspended:
        raise ValueError("the member is suspended")
    if sum(1 for _, m in HOLDS if m == member_id) >= config.MAX_HOLDS:
        raise ValueError("the member has too many holds")
    HOLDS.append((book_id, member_id))
    return len(holders(book_id))


def drop_hold(book_id, member_id):
    """Remove a hold; say whether there was one."""
    if (book_id, member_id) not in HOLDS:
        return False
    HOLDS.remove((book_id, member_id))
    return True


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: datetime.date = None
    due: datetime.date = None
    renewals: int = 0


LOANS = []
STORES.append(LOANS)


def date_loan(loan, day):
    """Say when the loan started and when it is due."""
    loan.lent = day
    loan.due = day + datetime.timedelta(days=config.LOAN_DAYS)


def overdue(day):
    """The loans that were due before day, the oldest first."""
    return sorted((l for l in LOANS if l.due < day), key=lambda l: l.due)


HISTORY = []  # [loan, the day it came back or None], the oldest first
STORES.append(HISTORY)


def note_loan(loan):
    HISTORY.append([loan, None])


def note_return(loan, day):
    for record in HISTORY:
        if record[0] is loan:
            record[1] = day


def history(member_id=None, book_id=None):
    """The records of a member, a book or everybody, the newest first."""
    found = [r for r in reversed(HISTORY)
             if member_id in (None, r[0].member_id) and book_id in (None, r[0].book_id)]
    return found[:config.HISTORY_LIMIT]


def popular():
    """(book, times lent) of the books lent most."""
    counts = [(b, sum(1 for loan, _ in HISTORY if loan.book_id == b.id)) for b in BOOKS]
    counts = sorted((c for c in counts if c[1]), key=lambda c: (-c[1], c[0].id))
    return counts[:config.POPULAR_COUNT]


def stats():
    return {"books": len(BOOKS), "members": len(MEMBERS), "loans": len(LOANS),
            "returns": sum(1 for _, back in HISTORY if back is not None)}


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def lend(book_id, member_id):
    """Lend a book and return the loan."""
    loan = Loan(book_id, member_id)
    LOANS.append(loan)
    note("loans", "lent book %d to member %d" % (book_id, member_id))
    return loan


def give_back(book_id):
    """End the book's loan and return it."""
    loan = find_loan(book_id)
    LOANS.remove(loan)
    note("loans", "book %d came back" % book_id)
    return loan


def clean_damage(damage):
    """What is wrong with a book, as it is kept."""
    if not isinstance(damage, str) or not 0 < len(damage.strip()) <= config.MAX_DAMAGE_LENGTH:
        raise ValueError("damage must be a short text")
    return damage.strip()


def damaged_books():
    return [b for b in BOOKS if b.damage]


def repair(book_id):
    """The book is whole again; return it."""
    broken = find_book(book_id)
    if broken is None:
        raise LookupError("no such book")
    if not broken.damage:
        raise ValueError("the book is not damaged")
    broken.damage = None
    return broken
LOG = []  # (number, kind, what), the newest first
STORES.append(LOG)
LOG_NUMBER = []  # the highest number given
STORES.append(LOG_NUMBER)


def note(kind, what):
    """Write one line in the library's log."""
    number = LOG_NUMBER.pop() + 1 if LOG_NUMBER else 1
    LOG_NUMBER.append(number)
    LOG.insert(0, (number, kind, what))
    del LOG[config.LOG_LIMIT:]


def log_entries(kind=None):
    """(number, what) of one kind, or of all, the newest first."""
    if kind not in (None, "books", "members", "loans"):
        raise ValueError("kind must be books, members or loans")
    return [(number, what) for number, of, what in LOG if kind in (None, of)]
def charge_fine(loan, day):
    """Add the fine of a loan returned on day to its member; return it."""
    days = max((day - loan.due).days, 0)
    fine = min(days * config.FINE_PER_DAY, config.MAX_FINE)
    find_member(loan.member_id).owes += fine
    return fine


def pay(member, amount):
    """Take a payment of a member's fines."""
    if type(amount) is not int or amount <= 0:
        raise ValueError("amount must be a whole number above 0")
    if amount > member.owes:
        raise ValueError("that is more than the member owes")
    member.owes -= amount


def debtors():
    """The members who owe money, the most first."""
    return sorted((m for m in MEMBERS if m.owes > 0), key=lambda m: (-m.owes, m.id))
