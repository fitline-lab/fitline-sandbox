"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models

# Handlers. Add new handlers just above the route table.
# Two handlers never share a line other than a blank one (see models.py).


def post_member(body, query):
    """Add a member when its name is valid."""
    if not isinstance(body, dict):
        return 400, {"error": "bad request"}
    name = body.get("name")
    if not isinstance(name, str) or not name or len(name) > config.MAX_NAME_LENGTH:
        return 400, {"error": "bad request"}
    member = models.add_member(name)
    return 201, {"id": member.id, "name": member.name}


def list_books(body, query):
    """GET /books: one page of books. ?page=1 is the first page."""
    try:
        page = int(query.get("page", "1"))
    except ValueError:
        return 400, {"error": "page must be a whole number"}
    if page < 1:
        return 400, {"error": "page must be 1 or more"}
    start = (page - 1) * config.PAGE_SIZE
    books = models.BOOKS[start:start + config.PAGE_SIZE]
    return 200, [book._asdict() for book in books]


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/members", post_member),
]
