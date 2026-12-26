"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models

# Handlers. Add new handlers just above the route table.
# Two handlers never share a line other than a blank one (see models.py).


def post_books(body, query):
    """Create a book from a valid title and author."""
    if not isinstance(body, dict):
        return 400, {"error": "bad request"}
    title = body.get("title")
    author = body.get("author")
    if not isinstance(title, str) or not title or len(title) > config.MAX_TITLE_LENGTH or not isinstance(author, str):
        return 400, {"error": "bad request"}
    book = models.add_book(title, author)
    return 201, {"id": book.id, "title": book.title, "author": book.author}


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("POST", "/books", post_books),
]
