"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models

# Commands. Add new command functions just above the command table.


def members_command(argv, out):
    """Print one line per member: the id, two spaces, the name."""
    for member in models.MEMBERS:
        print("%s  %s" % (member.id, member.name), file=out)


def books(args, out):
    """Print the books."""
    for book in models.BOOKS:
        print("%s  %s, by %s" % (book.id, book.title, book.author), file=out)


# The command table: name -> (function, help). Add new commands at the end.
COMMANDS = {
    "members": (members_command, "list the members"),
    "books": (books, "list the books"),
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
