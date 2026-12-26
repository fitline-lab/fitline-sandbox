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


def create_member(body, query):
    """POST /members: add a member and return its {"id", "name"} object."""
    if not isinstance(body, dict) or not isinstance(body.get("name"), str):
        return 400, {"error": "a name is required"}
    try:
        member = models.add_member(body["name"])
    except ValueError as error:
        return 400, {"error": str(error)}
    return 201, {"id": member.id, "name": member.name}


def list_books(body, query):
    """GET /books: one page of books, as {"id", "title", "author"} objects."""
    try:
        page = int(query.get("page", "1"))
    except ValueError:
        return 400, {"error": "page must be a whole number"}
    if page < 1:
        return 400, {"error": "page must be 1 or more"}
    start = (page - 1) * config.PAGE_SIZE
    chunk = models.BOOKS[start:start + config.PAGE_SIZE]
    return 200, [{"id": b.id, "title": b.title, "author": b.author} for b in chunk]


def post_returns(body, query):
    """Return a book and report the ended loan."""
    if not isinstance(body, dict) or not isinstance(body.get("book_id"), int):
        return 400, {"error": "bad request"}
    loan = models.give_back(body["book_id"])
    if loan is None:
        return 404, {"error": "book is not out"}
    return 200, {"book_id": loan.book_id, "member_id": loan.member_id}


def list_members(body, query):
    """GET /members: all members as {"id", "name"} objects."""
    return 200, [{"id": m.id, "name": m.name} for m in models.MEMBERS]


def borrow_book(body, query):
    """POST /loans: lend a book to a member. 409 when the book is already out."""
    if not isinstance(body, dict) or "book_id" not in body or "member_id" not in body:
        return 400, {"error": "body must have book_id and member_id"}
    loan = models.borrow(body["book_id"], body["member_id"])
    if loan is None:
        return 409, {"error": "the book is already out"}
    return 201, {"book_id": loan.book_id, "member_id": loan.member_id}


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", post_books),
    ("POST", "/returns", post_returns),
    ("GET", "/members", list_members),
    ("POST", "/loans", borrow_book),
]

ROUTES.append(("POST", "/members", create_member))
