"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models

# Handlers. Add new handlers just above the route table.
# Two handlers never share a line other than a blank one (see models.py).


def post_book(body, query):
    """Add a book when its title and author are valid."""
    if not isinstance(body, dict):
        return 400, {"error": "bad request"}
    title = body.get("title")
    author = body.get("author")
    if not isinstance(title, str) or not title or len(title) > config.MAX_TITLE_LENGTH:
        return 400, {"error": "bad request"}
    if not isinstance(author, str) or not author:
        return 400, {"error": "bad request"}
    book = models.add_book(title, author)
    return 201, {"id": book.id, "title": book.title, "author": book.author}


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


def post_return(body, query):
    """Return a book that is currently on loan."""
    if not isinstance(body, dict) or not isinstance(body.get("book_id"), int):
        return 400, {"error": "bad request"}
    loan = models.give_back(body["book_id"])
    if loan is None:
        return 404, {"error": "not found"}
    return 200, loan._asdict()


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("POST", "/books", post_book),
    ("GET", "/books", list_books),
    ("POST", "/returns", post_return),
]
