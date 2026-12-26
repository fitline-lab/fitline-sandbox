"""Data classes and the in-memory store. Add new classes at the end.

Two classes never share a line other than a blank one, so that a merge that
keeps both sides keeps each class whole.
"""

from collections import namedtuple

from shelf import config

# Every store. reset() empties them all.
STORES = []


def reset():
    """Empty every store. Tests call this first."""
    for store in STORES:
        store.clear()


Book = namedtuple("Book", ["id", "title", "author"])

BOOKS = []
STORES.append(BOOKS)


def add_book(title, author):
    """Add a book and return it. Ids start at 1."""
    book = Book(len(BOOKS) + 1, title, author)
    BOOKS.append(book)
    return book


Member = namedtuple("Member", "id name")
MEMBERS = []
STORES.append(MEMBERS)


def add_member(name):
    """Add a member and return it. Raise ValueError for a bad name."""
    if not name or len(name) > config.MAX_NAME_LENGTH:
        raise ValueError("a name of 1 to %d characters is needed" % config.MAX_NAME_LENGTH)
    member = Member(len(MEMBERS) + 1, name)
    MEMBERS.append(member)
    return member
