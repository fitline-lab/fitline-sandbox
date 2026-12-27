"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models

# Handlers. Add new handlers just above the route table.
# Two handlers never share a line other than a blank one (see models.py).


def list_books(body, query):
    """GET /books: one page of books. ?page=N counts from 1."""
    try:
        page = int(query.get("page", "1"))
    except ValueError:
        return 400, {"error": "page must be a whole number"}
    if page < 1:
        return 400, {"error": "page must be 1 or more"}
    start = (page - 1) * config.PAGE_SIZE
    chunk = models.BOOKS[start:start + config.PAGE_SIZE]
    return 200, [{"id": b.id, "title": b.title, "author": b.author} for b in chunk]


def return_book(body, query):
    """POST /returns: take a book back. 404 when it is not out."""
    book_id = body.get("book_id") if isinstance(body, dict) else None
    if not isinstance(book_id, int) or isinstance(book_id, bool):
        return 400, {"error": "book_id must be a whole number"}
    loan = models.give_back(book_id)
    if loan is None:
        return 404, {"error": "the book is not out"}
    return 200, {"book_id": loan.book_id, "member_id": loan.member_id}


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/returns", return_book),
]
