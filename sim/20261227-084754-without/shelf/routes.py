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


# The route table: (method, path, handler). Add new routes at the end.
ROUTES = [
    ("POST", "/members", post_member),
]
