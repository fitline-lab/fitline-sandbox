"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models

# Commands. Add new command functions just above the command table.


def list_books(argv, out):
    """Print one line per book: <id>  <title>, by <author>."""
    for book in models.BOOKS:
        print("%s  %s, by %s" % (book.id, book.title, book.author), file=out)


def list_members(argv, out):
    """Print one line per member: <id>  <name>."""
    for member in models.MEMBERS:
        print("%s  %s" % (member.id, member.name), file=out)


# The command table: name -> (function, help). Add new commands at the end.
COMMANDS = {
    "books": (list_books, "list the books"),
    "members": (list_members, "list the members"),
}


def main(argv=None, out=None):
    """Run one command. Return the exit code."""
    argv = sys.argv[1:] if argv is None else argv
    out = out or sys.stdout
    if not argv or argv[0] not in COMMANDS:
        print("usage: python3 -m shelf.cli <command>", file=out)
        for name, (_, text) in COMMANDS.items():
            print("  %s: %s" % (name, text), file=out)
        return 2
    function, _ = COMMANDS[argv[0]]
    function(argv[1:], out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
