"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models

# Handlers. Add new handlers just above the route table.
# Two handlers never share a line other than a blank one (see models.py).


def list_books(body, query):
    """GET /books: one page of books. ?page=2 gives the second page."""
    try:
        page = int(query.get("page", "1"))
    except ValueError:
        return 400, {"error": "page must be a number"}
    if page < 1:
        return 400, {"error": "page must be 1 or more"}
    start = (page - 1) * config.PAGE_SIZE
    return 200, [book._asdict() for book in models.BOOKS[start:start + config.PAGE_SIZE]]


def post_loan(body, query):
    """POST /loans: lend a book to a member. 409 when the book is already out."""
    if not isinstance(body, dict) or type(body.get("book_id")) is not int or type(body.get("member_id")) is not int:
        return 400, {"error": "body must be {\"book_id\": number, \"member_id\": number}"}
    loan = models.borrow(body["book_id"], body["member_id"])
    if loan is None:
        return 409, {"error": "the book is already out"}
    return 201, loan._asdict()


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/loans", post_loan),
]
