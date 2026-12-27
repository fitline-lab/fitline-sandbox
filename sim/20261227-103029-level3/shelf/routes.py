"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models

# Handlers. Add new handlers just above the route table.
# Two handlers never share a line other than a blank one (see models.py).


def list_members(body, query):
    return 200, [{"id": member.id, "name": member.name} for member in models.MEMBERS]


def post_books(body, query):
    """Add a book when its title and author are valid."""
    if not isinstance(body, dict):
        return 400, {"error": "bad body"}
    title = body.get("title")
    author = body.get("author")
    if not isinstance(title, str) or not title or len(title) > config.MAX_TITLE_LENGTH:
        return 400, {"error": "bad title"}
    if not isinstance(author, str) or not author:
        return 400, {"error": "bad author"}
    return 201, models.add_book(title, author)._asdict()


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


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("GET", "/books", list_books),
    ("GET", "/members", list_members),
    ("POST", "/books", post_books),
]
