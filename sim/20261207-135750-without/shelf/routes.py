"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models

# Handlers. Add new handlers just above the route table.
# Two handlers never share a line other than a blank one (see models.py).


def get_books(body, query):
    page = int(query.get("page", "1"))
    start = (page - 1) * config.PAGE_SIZE
    return 200, [book._asdict() for book in models.BOOKS[start:start + config.PAGE_SIZE]]
def get_members(body, query):
    return 200, [member._asdict() for member in models.MEMBERS]


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("GET", "/books", get_books),
    ("GET", "/members", get_members),
]
