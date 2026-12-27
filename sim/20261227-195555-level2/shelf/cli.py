"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        if book.reference:
            line += " (reference)"
        print(line, file=out)


def books_command(args, out):
    books = list(models.BOOKS)
    print_books(books, out)


def members_command(args, out):
    for member in models.MEMBERS:
        line = "%d  %s" % (member.id, member.name)
        print(line, file=out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def references_command(args, out):
    books = [book for book in models.BOOKS if book.reference]
    if not books:
        print("no reference books", file=out)
    else:
        print_books(books, out)


def change_reference_command(args, out, reference):
    value = args[0] if args else None
    try:
        book_id = int(value) if value is not None else None
    except ValueError:
        book_id = None
    try:
        book = models.set_reference(book_id, reference)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("book %d %s" % (book.id, "stays in the library" if reference else "can be lent"),
          file=out)


def add_book_command(args, out):
    words = list(args)
    isbn = None
    if "--isbn" in words:
        index = words.index("--isbn")
        isbn = words[index + 1] if index + 1 < len(words) else ""
        words = words[:index]
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def isbn_command(args, out):
    book = models.find_isbn(args[0] if args else None)
    if book is None:
        print("no such book", file=out)
        return 1
    print_books([book], out)


def add_member_command(args, out):
    try:
        member = models.add_member(" ".join(args))
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


def log_command(args, out):
    kind = args[0] if args else None
    if len(args) > 1 or (kind is not None and kind not in ("books", "members", "loans")):
        print("kind must be books, members or loans", file=out)
        return 1
    entries = models.LOGS
    if kind == "books":
        entries = [entry for entry in entries if entry.what.startswith("added book ")]
    elif kind == "members":
        entries = [entry for entry in entries if entry.what.startswith("added member ")]
    elif kind == "loans":
        entries = [entry for entry in entries
                   if entry.what.startswith("lent book ") or entry.what.startswith("book ")]
    if not entries:
        print("the log is empty", file=out)
    else:
        for entry in reversed(entries):
            print("%d  %s" % (entry.number, entry.what), file=out)


def clear_log_command(args, out):
    count = len(models.LOGS)
    models.LOGS.clear()
    print("cleared %d entries" % count, file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "references": (references_command, "list the reference books"),
    "reference": (lambda args, out: change_reference_command(args, out, True),
                  "make a book reference-only: reference ID"),
    "unreference": (lambda args, out: change_reference_command(args, out, False),
                    "make a reference book lendable: unreference ID"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER]"),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "log": (log_command, "show the log: log [KIND]"),
    "clear-log": (clear_log_command, "clear the log"),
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
