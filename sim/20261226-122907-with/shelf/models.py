"""Data classes and the in-memory store. Add new classes at the end.

Two classes never share a line other than a blank one, so that a merge that
keeps both sides keeps each class whole.
"""

from collections import namedtuple

from shelf import config

# Every store. reset() empties them all.
STORES = []


def reset():
    """Empty every store. Tests call this first."""
    for store in STORES:
        store.clear()


Member = namedtuple("Member", "id name")

MEMBERS = []
STORES.append(MEMBERS)


def add_member(name):
    """Add and return a member, enforcing the configured name limit."""
    if len(name) > config.MAX_NAME_LENGTH:
        raise ValueError("member name is too long")
    member = Member(len(MEMBERS) + 1, name)
    MEMBERS.append(member)
    return member
