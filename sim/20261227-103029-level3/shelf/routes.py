"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models

# Handlers. Add new handlers just above the route table.
# Two handlers never share a line other than a blank one (see models.py).


def list_members(body, query):
    return 200, [{"id": member.id, "name": member.name} for member in models.MEMBERS]


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("GET", "/members", list_members),
]
