"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models

# Handlers. Add new handlers just above the route table.
# Two handlers never share a line other than a blank one (see models.py).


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


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("POST", "/books", post_books),
]
