"""The command line: python3 -m shelf.cli <command>."""

import io
import sys

from shelf import models


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        print(line, file=out)


_print_books_without_reference = print_books


def print_books(books, out):
    """Print book lines, adding the reference marker after other markers."""
    books = list(books)
    buffer = io.StringIO()
    _print_books_without_reference(books, buffer)
    for book, line in zip(books, buffer.getvalue().splitlines()):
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
    references = [book for book in models.BOOKS if book.reference]
    if references:
        print_books(references, out)
    else:
        print("no reference books", file=out)


def reference_command(args, out):
    return change_reference_command(args, out, True)


def unreference_command(args, out):
    return change_reference_command(args, out, False)


def change_reference_command(args, out, reference):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        print("id is needed", file=out)
        return 1
    book = models.find_book(book_id)
    if book is None:
        print("no such book", file=out)
        return 1
    try:
        models.set_reference(book, reference)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    if reference:
        print("book %d stays in the library" % book.id, file=out)
    else:
        print("book %d can be lent" % book.id, file=out)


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
    book = models.find_book_by_isbn(args[0] if args else "")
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


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER]"),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
}

COMMANDS.update({
    "references": (references_command, "list the reference books"),
    "reference": (reference_command, "make a book stay in the library: reference ID"),
    "unreference": (unreference_command, "make a book lendable: unreference ID"),
})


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
