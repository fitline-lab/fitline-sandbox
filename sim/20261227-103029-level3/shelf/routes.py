"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models

# Handlers. Add new handlers just above the route table.
# Two handlers never share a line other than a blank one (see models.py).


def create_member(body, query):
    """Create a member from the request body."""
    if not isinstance(body, dict):
        return 400, {"error": "invalid member name"}
    name = body.get("name")
    if not isinstance(name, str) or not name or len(name) > config.MAX_NAME_LENGTH:
        return 400, {"error": "invalid member name"}
    member = models.add_member(name)
    return 201, {"id": member.id, "name": member.name}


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


def post_loan(body, query):
    """POST /loans: lend a book to a member. 409 when the book is already out."""
    if not isinstance(body, dict) or type(body.get("book_id")) is not int or type(body.get("member_id")) is not int:
        return 400, {"error": "body must be {\"book_id\": number, \"member_id\": number}"}
    loan = models.borrow(body["book_id"], body["member_id"])
    if loan is None:
        return 409, {"error": "the book is already out"}
    return 201, loan._asdict()


def post_returns(body, query):
    """Return a book and report the ended loan."""
    if not isinstance(body, dict):
        return 400, {"error": "bad body"}
    book_id = body.get("book_id")
    if not isinstance(book_id, int) or isinstance(book_id, bool):
        return 400, {"error": "bad book_id"}
    loan = models.give_back(book_id)
    if loan is None:
        return 404, {"error": "book is not out"}
    return 200, loan._asdict()


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", post_books),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/loans", post_loan),
    ("POST", "/returns", post_returns),
]
