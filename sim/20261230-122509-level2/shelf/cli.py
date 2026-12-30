"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        if book.damage is not None:
            line += " (damaged)"
        print(line, file=out)


def books_command(args, out):
    books = list(models.BOOKS)
    print_books(books, out)


def damaged_command(args, out):
    damaged = [book for book in models.BOOKS if book.damage is not None]
    if not damaged:
        print("no damaged books", file=out)
    else:
        print_books(damaged, out)


def repair_command(args, out):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        print("no such book", file=out)
        return 1
    book = models.find_book(book_id)
    if book is None:
        print("no such book", file=out)
        return 1
    if book.damage is None:
        print("the book is not damaged", file=out)
        return 1
    book.damage = None
    print("repaired book %d" % book.id, file=out)


def members_command(args, out):
    for member in models.MEMBERS:
        line = "%d  %s" % (member.id, member.name)
        if member.suspended:
            line += " (suspended)"
        print(line, file=out)


def set_suspended_command(args, out, suspended):
    if not args:
        print("id is needed", file=out)
        return 1
    try:
        member_id = int(args[0])
    except ValueError:
        print("no such member", file=out)
        return 1
    member = models.set_suspended(member_id, suspended)
    if member is None:
        print("no such member", file=out)
        return 1
    if suspended:
        print("member %d suspended" % member.id, file=out)
    else:
        print("member %d can borrow again" % member.id, file=out)


def suspend_command(args, out):
    return set_suspended_command(args, out, True)


def unsuspend_command(args, out):
    return set_suspended_command(args, out, False)


def suspended_command(args, out):
    for member in sorted(models.MEMBERS, key=lambda m: m.id):
        if member.suspended:
            print("%d  %s" % (member.id, member.name), file=out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def add_book_command(args, out):
    words = list(args)
    isbn = None
    if "--isbn" in words:
        index = words.index("--isbn")
        isbn = words[index + 1] if index + 1 < len(words) else None
        words = words[:index]
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    models.log("added book %d" % book.id)
    print("added book %d" % book.id, file=out)


def isbn_command(args, out):
    try:
        isbn = models.normalize_isbn(" ".join(args))
    except ValueError:
        isbn = None
    book = models.find_isbn(isbn) if isbn else None
    if book is None:
        print("no such book", file=out)
        return 1
    print_books([book], out)


def log_command(args, out):
    kind = args[0] if args else None
    if kind not in (None, "books", "members", "loans"):
        print("kind must be books, members or loans", file=out)
        return 1
    entries = list(reversed(models.LOG))
    if kind == "books":
        entries = [e for e in entries if e.what.startswith("added book")]
    elif kind == "members":
        entries = [e for e in entries if e.what.startswith("added member")]
    elif kind == "loans":
        entries = [e for e in entries if e.what.startswith("lent book") or e.what.startswith("book ")]
    if not entries:
        print("the log is empty", file=out)
    else:
        for entry in entries:
            print("%d  %s" % (entry.number, entry.what), file=out)


def clear_log_command(args, out):
    print("cleared %d entries" % models.clear_log(), file=out)


def add_member_command(args, out):
    try:
        member = models.add_member(" ".join(args))
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    models.log("added member %d" % member.id)
    print("added member %d" % member.id, file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books"),
    "damaged": (damaged_command, "list damaged books"),
    "repair": (repair_command, "repair a book: repair ID"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER]"),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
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
