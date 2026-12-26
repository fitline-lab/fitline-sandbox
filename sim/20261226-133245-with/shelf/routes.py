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


def return_book(body, query):
    """POST /returns: take a book back. Answers the ended loan, or 404 when it is not out."""
    book_id = body.get("book_id") if isinstance(body, dict) else None
    if not isinstance(book_id, int) or isinstance(book_id, bool):
        return 400, {"error": "book_id must be a number"}
    loan = models.give_back(book_id)
    if loan is None:
        return 404, {"error": "the book is not out"}
    return 200, loan._asdict()


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", post_books),
    ("POST", "/returns", return_book),
]
