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

# Every book, in the order added.
BOOKS = []
STORES.append(BOOKS)


def add_book(title, author):
    """Add a book with the next id, counting from 1, and return it."""
    book = Book(len(BOOKS) + 1, title, author)
    BOOKS.append(book)
    return book
