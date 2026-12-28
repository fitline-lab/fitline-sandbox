"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        if models.is_out(book.id):
            line += " (out)"
        print(line, file=out)


def parse_book_options(args):
    """Read --sort VALUE (or --sort=VALUE) and --available from args. Return (sort, available)."""
    sort, available = None, None
    args = list(args)
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--sort":
            sort = args[i + 1] if i + 1 < len(args) else ""
            i += 2
            continue
        if arg.startswith("--sort="):
            sort = arg[len("--sort="):]
        elif arg == "--available":
            available = "yes"
        i += 1
    return sort, available


def books_command(args, out):
    sort, available = parse_book_options(args)
    try:
        books = models.select_books(list(models.BOOKS), sort=sort, available=available)
    except ValueError as err:
        print(str(err), file=out)
        return 1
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


def search_command(args, out):
    books = models.select_books(list(models.BOOKS), q=" ".join(args))
    if not books:
        print("no books found", file=out)
        return 0
    print_books(books, out)


def authors_command(args, out):
    for author, count in models.authors():
        print("%s  %d" % (author, count), file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books: books [--sort title|author] [--available]"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and how many books each has"),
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
