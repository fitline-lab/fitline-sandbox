"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models

# Handlers. Add new handlers just above the route table.
# Two handlers never share a line other than a blank one (see models.py).


def create_book(body, query):
    """Create a book from the request body."""
    if not isinstance(body, dict):
        return 400, {"error": "bad request"}

    title = body.get("title")
    if (
        not isinstance(title, str)
        or not title
        or len(title) > config.MAX_TITLE_LENGTH
        or "author" not in body
    ):
        return 400, {"error": "bad request"}

    book = models.add_book(title, body["author"])
    return 201, book._asdict()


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


def create_member(body, query):
    """Create a member from the request body."""
    if not isinstance(body, dict):
        return 400, {"error": "bad request"}

    name = body.get("name")
    if not isinstance(name, str) or not name or len(name) > config.MAX_NAME_LENGTH:
        return 400, {"error": "bad request"}

    member = models.add_member(name)
    return 201, member._asdict()


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("POST", "/members", create_member),
]
