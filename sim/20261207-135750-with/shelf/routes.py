"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models

# Handlers. Add new handlers just above the route table.
# Two handlers never share a line other than a blank one (see models.py).


def post_books(body, query):
    title = (body or {}).get("title", "")
    if not title or len(title) > config.MAX_TITLE_LENGTH:
        return 400, {"error": "a title of 1 to %d characters is needed" % config.MAX_TITLE_LENGTH}
    return 201, models.add_book(title, (body or {}).get("author", ""))._asdict()
def get_books(body, query):
    page = int(query.get("page", "1"))
    start = (page - 1) * config.PAGE_SIZE
    return 200, [book._asdict() for book in models.BOOKS[start:start + config.PAGE_SIZE]]
def post_members(body, query):
    try:
        return 201, models.add_member((body or {}).get("name", ""))._asdict()
    except ValueError as bad_name:
        return 400, {"error": str(bad_name)}
def get_members(body, query):
    return 200, [member._asdict() for member in models.MEMBERS]
def post_returns(body, query):
    ended = models.give_back((body or {}).get("book_id"))
    if ended is None:
        return 404, {"error": "the book is not out"}
    return 200, ended._asdict()
def post_loans(body, query):
    wanted = body or {}
    loan = models.borrow(wanted.get("book_id"), wanted.get("member_id"))
    if loan is None:
        return 409, {"error": "the book is already out"}
    return 201, loan._asdict()


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("POST", "/books", post_books),
    ("GET", "/books", get_books),
    ("POST", "/members", post_members),
    ("GET", "/members", get_members),
    ("POST", "/returns", post_returns),
    ("POST", "/loans", post_loans),
]
