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


def get_members(body, query):
    return 200, [{"id": member.id, "name": member.name} for member in models.MEMBERS]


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


def borrow_book(body, query):
    """POST /loans: lend a book to a member. 409 when the book is already out."""
    if not isinstance(body, dict):
        return 400, {"error": "the body must be a JSON object"}
    book_id = body.get("book_id")
    member_id = body.get("member_id")
    if not _is_whole_number(book_id) or not _is_whole_number(member_id):
        return 400, {"error": "book_id and member_id must be whole numbers"}
    loan = models.borrow(book_id, member_id)
    if loan is None:
        return 409, {"error": "the book is already out"}
    return 201, loan._asdict()


def _is_whole_number(value):
    """True for an int, but not for a bool (which is an int in Python)."""
    return isinstance(value, int) and not isinstance(value, bool)


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("POST", "/books", post_book),
    ("GET", "/members", get_members),
    ("GET", "/books", list_books),
    ("POST", "/members", post_member),
    ("POST", "/loans", borrow_book),
    ("POST", "/returns", post_return),
]
