"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models, routes


def print_books(books, out):
    """Print book objects (as routes.book_json gives them), one line each."""
    for book in books:
        line = "%d  %s, by %s" % (book["id"], book["title"], book["author"])
        if book["rating"] is not None:
            line += " *%.1f" % book["rating"]
        print(line, file=out)


def books_command(args, out):
    books = [routes.book_json(b) for b in models.BOOKS]
    print_books(books, out)


def rate_command(args, out):
    if len(args) != 2:
        print("usage: rate BOOK_ID STARS", file=out)
        return 2
    # Text that is not a number goes on as it is, and the route refuses it.
    book_id, stars = args
    try:
        book_id = int(book_id)
    except ValueError:
        pass
    try:
        stars = int(stars)
    except ValueError:
        pass
    status, data = routes.rate_book({"id": book_id, "stars": stars}, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("book %d rated %.1f" % (data["id"], data["rating"]), file=out)


def top_command(args, out):
    _, books = routes.top_books(None, {})
    if not books:
        print("no rated books", file=out)
        return
    print_books(books, out)


def members_command(args, out):
    for member in models.MEMBERS:
        line = "%d  %s" % (member.id, member.name)
        print(line, file=out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def add_book_command(args, out):
    words = list(args)
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def add_member_command(args, out):
    try:
        member = models.add_member(" ".join(args))
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "rate": (rate_command, "rate a book from 1 to 5 stars: rate BOOK_ID STARS"),
    "top": (top_command, "list the best rated books"),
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
    return function(argv[1:], out) or 0


if __name__ == "__main__":
    sys.exit(main())
