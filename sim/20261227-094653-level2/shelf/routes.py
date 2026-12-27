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


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("POST", "/books", create_book),
]
