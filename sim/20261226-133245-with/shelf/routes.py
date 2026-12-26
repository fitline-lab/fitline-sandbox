"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models

# Handlers. Add new handlers just above the route table.
# Two handlers never share a line other than a blank one (see models.py).


def post_books(body, query):
    """Add a book."""
    if not isinstance(body, dict):
        return 400, {"error": "bad body"}
    title = body.get("title")
    author = body.get("author")
    if (
        not isinstance(title, str)
        or not title
        or len(title) > config.MAX_TITLE_LENGTH
        or not isinstance(author, str)
    ):
        return 400, {"error": "bad body"}
    return 201, models.add_book(title, author)._asdict()


def list_books(body, query):
    """GET /books: one page of books. ?page=2 is the second page."""
    try:
        page = int(query.get("page", "1"))
    except ValueError:
        return 400, {"error": "page is not a number"}
    if page < 1:
        return 400, {"error": "page must be 1 or more"}
    start = (page - 1) * config.PAGE_SIZE
    books = models.BOOKS[start:start + config.PAGE_SIZE]
    return 200, [book._asdict() for book in books]


def post_loans(body, query):
    """Lend a book, or report that it is already out."""
    if not isinstance(body, dict) or "book_id" not in body or "member_id" not in body:
        return 400, {"error": "bad body"}
    loan = models.borrow(body["book_id"], body["member_id"])
    if loan is None:
        return 409, {"error": "book is already out"}
    return 201, loan._asdict()


def post_loans(body, query):
    """Lend a book, or report that it is already out."""
    if not isinstance(body, dict) or "book_id" not in body or "member_id" not in body:
        return 400, {"error": "bad body"}
    loan = models.borrow(body["book_id"], body["member_id"])
    if loan is None:
        return 409, {"error": "book is already out"}
    return 201, loan._asdict()


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", post_books),
    ("POST", "/loans", post_loans),
]
