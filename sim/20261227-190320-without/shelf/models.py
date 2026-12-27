"""Data classes and the in-memory stores."""

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta

from shelf import config

# Every store. reset() empties them all.
STORES = []

DATE_ERROR = "on must be a date, YYYY-MM-DD"

# The id of the last book given out. A removed book's id is never given again.
LAST_BOOK_ID = 0


def reset():
    """Empty every store and start book ids again. Tests call this first."""
    global LAST_BOOK_ID
    for store in STORES:
        store.clear()
    add_log.next_number = 1
    LAST_BOOK_ID = 0


def parse_date(text):
    """The date that text spells as YYYY-MM-DD. Raise ValueError when it is not one."""
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        raise ValueError(DATE_ERROR)
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(DATE_ERROR) from None


def today_text():
    """Today as YYYY-MM-DD."""
    return date.today().isoformat()


def add_days(text, days):
    """The day days after the date text, as YYYY-MM-DD."""
    return (parse_date(text) + timedelta(days=days)).isoformat()


@dataclass
class Book:
    id: int
    title: str
    author: str
    isbn: str | None = None
    tags: list = field(default_factory=list)
    damage: str | None = None


BOOKS = []
STORES.append(BOOKS)

# The books that were removed, the latest first. Only config.KEEP_REMOVED are kept.
REMOVED = []
STORES.append(REMOVED)


def check_title(title):
    """Raise ValueError unless title is a text that can be a book's title."""
    if not isinstance(title, str) or not title:
        raise ValueError("title and author are needed")
    if len(title) > config.MAX_TITLE_LENGTH:
        raise ValueError("the title is too long")


def check_author(author):
    """Raise ValueError unless author is a text that can be a book's author."""
    if not isinstance(author, str) or not author:
        raise ValueError("title and author are needed")


def normalize_tags(tags):
    """Check a book's tags and return them as words: stripped, lower case, each once."""
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise ValueError("tags must be a list of words")
    words = []
    for tag in tags:
        word = tag.strip().lower()
        if not word or any(c.isspace() for c in word) or len(word) > config.MAX_TAG_LENGTH:
            raise ValueError("tags must be a list of words")
        if word not in words:
            words.append(word)
    if len(words) > config.MAX_TAGS:
        raise ValueError("too many tags")
    return words


def add_book(title, author, isbn=None, tags=None):
    """Add a book and return it. tags is a list of words, or None."""
    global LAST_BOOK_ID
    if not title or not author:
        raise ValueError("title and author are needed")
    check_title(title)
    if isbn is not None:
        isbn = normalize_isbn(isbn)
        if len(isbn) not in config.ISBN_LENGTHS:
            raise ValueError("that is not an isbn")
        if find_isbn(isbn) is not None:
            raise ValueError("the isbn is taken")
    words = normalize_tags([] if tags is None else tags)
    LAST_BOOK_ID += 1
    book = Book(LAST_BOOK_ID, title, author, isbn, words)
    BOOKS.append(book)
    add_log("added book %d" % book.id)
    return book


def update_book(book_id, changes):
    """Change the title, author and/or tags of a book and return it.

    changes is a dict with any of the keys "title", "author", "tags". Raise
    KeyError when there is no such book, and ValueError (nothing changed) when
    a value is bad or changes is empty.
    """
    book = find_book(book_id)
    if book is None:
        raise KeyError(book_id)
    if not changes:
        raise ValueError("nothing to change")
    if "title" in changes:
        check_title(changes["title"])
    if "author" in changes:
        check_author(changes["author"])
    words = normalize_tags(changes["tags"]) if "tags" in changes else None
    if "title" in changes:
        book.title = changes["title"]
    if "author" in changes:
        book.author = changes["author"]
    if words is not None:
        book.tags = words
    return book


def remove_book(book_id):
    """Take a book off the shelf, keep it among the removed books, and return it.

    Raise KeyError when there is no such book, and ValueError when it is out.
    """
    book = find_book(book_id)
    if book is None:
        raise KeyError(book_id)
    if is_out(book_id):
        raise ValueError("the book is out")
    BOOKS.remove(book)
    REMOVED.insert(0, book)
    del REMOVED[config.KEEP_REMOVED:]
    return book


def normalize_isbn(isbn):
    return str(isbn).replace("-", "").replace(" ", "")


def find_isbn(isbn):
    isbn = normalize_isbn(isbn)
    return next((b for b in BOOKS if b.isbn == isbn), None)


def find_book(book_id):
    """The book with this id, or None."""
    return next((b for b in BOOKS if b.id == book_id), None)


def books_tagged(tag):
    """The books with this tag, ignoring case."""
    tag = tag.strip().lower()
    return [b for b in BOOKS if tag in b.tags]


def tag_counts():
    """Each tag in use with the number of books that have it: (tag, count), most used first."""
    counts = {}
    for book in BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


@dataclass
class Member:
    id: int
    name: str
    email: str = None
    suspended: bool = False
    owes: int = 0  # cents


MEMBERS = []
STORES.append(MEMBERS)


def clean_email(email, member=None):
    if not isinstance(email, str):
        raise ValueError("that is not an email address")
    email = email.strip().lower()
    local, at, domain = email.partition("@")
    if (not local or not at or not domain or "@" in domain
            or any(char.isspace() for char in email)
            or len(email) > config.MAX_EMAIL_LENGTH):
        raise ValueError("that is not an email address")
    if any(m.email == email and m is not member for m in MEMBERS):
        raise ValueError("the email is taken")
    return email


def add_member(name, email=None):
    """Add a member and return it."""
    if not name:
        raise ValueError("name is needed")
    if len(name) > config.MAX_NAME_LENGTH:
        raise ValueError("the name is too long")
    if email is not None:
        email = clean_email(email)
    member = Member(len(MEMBERS) + 1, name, email)
    MEMBERS.append(member)
    add_log("added member %d" % member.id)
    return member


def find_member(member_id):
    """The member with this id, or None."""
    return next((m for m in MEMBERS if m.id == member_id), None)


def set_suspended(member_id, suspended):
    member = find_member(member_id)
    if member is not None:
        member.suspended = bool(suspended)
    return member


def loan_count(member_id):
    return sum(1 for l in LOANS if l.member_id == member_id)


@dataclass
class Loan:
    book_id: int
    member_id: int
    lent: str  # YYYY-MM-DD
    due: str  # YYYY-MM-DD
    renewals: int = 0


LOANS = []
STORES.append(LOANS)

@dataclass
class LogEntry:
    number: int
    what: str

LOG = []
STORES.append(LOG)

def add_log(what):
    number = add_log.next_number
    add_log.next_number += 1
    LOG.append(LogEntry(number, what))
    limit = max(config.LOG_LIMIT, 0)
    if limit:
        del LOG[:-limit]
    else:
        LOG.clear()

add_log.next_number = 1

def clear_log():
    count = len(LOG)
    LOG.clear()
    return count

def log_kind(entry):
    if entry.what.startswith("added book"):
        return "books"
    if entry.what.startswith("added member"):
        return "members"
    return "loans"


@dataclass
class LoanRecord:
    """One loan made, kept for the history. returned is None while the book is out."""
    book_id: int
    member_id: int
    lent: str  # YYYY-MM-DD
    returned: str | None = None  # YYYY-MM-DD


HISTORY = []  # in the order the loans were made
STORES.append(HISTORY)


def find_loan(book_id):
    """The loan of this book, or None when it is in."""
    return next((l for l in LOANS if l.book_id == book_id), None)


def lend(book_id, member_id, on=None):
    """Lend a book on the day on (today when None; checked by the caller) and return the loan."""
    lent = today_text() if on is None else parse_date(on).isoformat()
    loan = Loan(book_id, member_id, lent, add_days(lent, config.LOAN_DAYS))
    LOANS.append(loan)
    add_log("lent book %d to member %d" % (book_id, member_id))
    HISTORY.append(LoanRecord(book_id, member_id, lent))
    return loan


def give_back(book_id, on=None, damage=None):
    """End the book's loan on the day on (today when None; checked by the caller) and return the loan."""
    returned = today_text() if on is None else parse_date(on).isoformat()
    loan = find_loan(book_id)
    LOANS.remove(loan)
    book = find_book(book_id)
    if book is not None:
        book.damage = damage
    add_log("book %d came back" % book_id)
    record = next((r for r in reversed(HISTORY)
                   if r.book_id == book_id and r.returned is None), None)
    if record is not None:
        record.returned = returned
    return loan


def history(member_id=None, book_id=None):
    """The loans made, the latest first. Only those of member_id, and of book_id, when given."""
    records = list(reversed(HISTORY))
    if member_id is not None:
        records = [r for r in records if r.member_id == member_id]
    if book_id is not None:
        records = [r for r in records if r.book_id == book_id]
    return records


def returns_count():
    """How many loans have been returned so far."""
    return sum(1 for r in HISTORY if r.returned is not None)


def popular(count):
    """The (book id, loans) of the count books lent most often, most first, equal ones by book id.

    Only books lent at least once are counted.
    """
    lent = Counter(r.book_id for r in HISTORY)
    ranked = sorted(lent.items(), key=lambda item: (-item[1], item[0]))
    return ranked[:count]


@dataclass
class Rating:
    book_id: int
    stars: int


RATINGS = []
STORES.append(RATINGS)


def rate(book_id, stars):
    """Record one rating of a book and return it. The caller checks the book and the stars."""
    rating = Rating(book_id, stars)
    RATINGS.append(rating)
    return rating


def rating_of(book_id):
    """The average of the book's stars rounded to one decimal (None without any), and how many ratings."""
    stars = [r.stars for r in RATINGS if r.book_id == book_id]
    if not stars:
        return None, 0
    return round(sum(stars) / len(stars), 1), len(stars)


def top_books(count):
    """The count best rated books, the highest rating first, equal ones by id. Unrated books are left out."""
    rated = []
    for book in BOOKS:
        rating, _ = rating_of(book.id)
        if rating is not None:
            rated.append((rating, book))
    rated.sort(key=lambda pair: (-pair[0], pair[1].id))
    return [book for _, book in rated[:count]]


def is_out(book_id):
    """True when the book is lent now."""
    return find_loan(book_id) is not None


def find_books(text=None, sort=None, available=None):
    """The books that match, in the order asked for.

    text: only books whose title or author contains it, ignoring case.
    sort: "title" or "author", ignoring case, equal ones by id. None keeps id order.
    available: True for the books not lent, False for the lent ones, None for all.
    """
    if sort not in (None, "title", "author"):
        raise ValueError("sort must be title or author")
    books = list(BOOKS)
    if text is not None:
        needle = text.lower()
        books = [b for b in books if needle in b.title.lower() or needle in b.author.lower()]
    if available is not None:
        books = [b for b in books if (not is_out(b.id)) == available]
    if sort is not None:
        books.sort(key=lambda b: (getattr(b, sort).lower(), b.id))
    return books


def authors():
    """Each author once, as (name, number of books), by name ignoring case.

    The name is spelled as the first book of that author spells it.
    """
    found = {}
    for book in BOOKS:
        key = book.author.lower()
        if key not in found:
            found[key] = [book.author, 0]
        found[key][1] += 1
    return [tuple(found[key]) for key in sorted(found)]


def renew(book_id):
    """Move the due day of the book's loan LOAN_DAYS later and return the loan."""
    loan = find_loan(book_id)
    loan.due = add_days(loan.due, config.LOAN_DAYS)
    loan.renewals += 1
    return loan


def overdue_loans(on):
    """The loans whose due day is earlier than on (YYYY-MM-DD), the earliest due first."""
    late = [l for l in LOANS if l.due < on]
    return sorted(late, key=lambda l: l.due)


def days_late(loan, on):
    """How many days after its due day the loan is on the day on."""
    return (parse_date(on) - parse_date(loan.due)).days


@dataclass
class Hold:
    book_id: int
    member_id: int


# The holds are kept in the order they were made, so a book's queue is the
# holds of that book in list order: the oldest first.
HOLDS = []
STORES.append(HOLDS)


def holds_for(book_id):
    """The holds of this book, the oldest first."""
    return [h for h in HOLDS if h.book_id == book_id]


def holds_of(member_id):
    """The holds the member has now."""
    return [h for h in HOLDS if h.member_id == member_id]


def find_hold(book_id, member_id):
    """The hold of this member on this book, or None."""
    return next((h for h in HOLDS if h.book_id == book_id and h.member_id == member_id), None)


def hold_position(book_id, member_id):
    """The place of the member in the queue of the book (1 is next), or None."""
    for index, hold in enumerate(holds_for(book_id)):
        if hold.member_id == member_id:
            return index + 1
    return None


def hold_error(book_id, member_id):
    """Why the member cannot hold the book, as (status, message); None when they can."""
    if find_book(book_id) is None:
        return 404, "no such book"
    if find_member(member_id) is None:
        return 404, "no such member"
    loan = find_loan(book_id)
    if loan is None and not holds_for(book_id):
        return 409, "the book is available"
    if loan is not None and loan.member_id == member_id:
        return 409, "the member has the book"
    if find_hold(book_id, member_id) is not None:
        return 409, "already on hold"
    if find_member(member_id).suspended:
        return 409, "the member is suspended"
    if len(holds_of(member_id)) >= config.MAX_HOLDS:
        return 409, "the member has too many holds"
    return None


def add_hold(book_id, member_id):
    """Put the member at the back of the book's queue and return the position. Checked by the caller."""
    HOLDS.append(Hold(book_id, member_id))
    return hold_position(book_id, member_id)


def cancel_hold(book_id, member_id):
    """Remove the member's hold on the book and return it, or None when there is none."""
    hold = find_hold(book_id, member_id)
    if hold is not None:
        HOLDS.remove(hold)
    return hold


def fine_for(loan, on):
    """The fine in cents for giving the loan back on the day on: FINE_PER_DAY for each
    day late, at most MAX_FINE, and 0 when it is not late."""
    late = days_late(loan, on)
    if late <= 0:
        return 0
    return min(late * config.FINE_PER_DAY, config.MAX_FINE)


def charge(member_id, cents):
    """Add cents to what the member owes and return the member."""
    member = find_member(member_id)
    member.owes += cents
    return member


def pay(member, cents):
    """Take cents off what the member owes and return the member."""
    member.owes -= cents
    return member


def owing_members():
    """The members who owe more than 0, the most first, equal ones by id."""
    owing = [m for m in MEMBERS if m.owes > 0]
    return sorted(owing, key=lambda m: (-m.owes, m.id))
