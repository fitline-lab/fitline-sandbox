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


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("POST", "/books", post_books),
]
