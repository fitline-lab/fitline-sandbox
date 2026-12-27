"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models

# Handlers. Add new handlers just above the route table.
# Two handlers never share a line other than a blank one (see models.py).


def post_loan(body, query):
    """Lend a book to a member."""
    loan = models.borrow(body["book_id"], body["member_id"])
    if loan is None:
        return 409, {"error": "book is already out"}
    return 201, {"book_id": loan.book_id, "member_id": loan.member_id}


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("POST", "/loans", post_loan),
]
