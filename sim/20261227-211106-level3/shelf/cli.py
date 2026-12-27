"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        if models.is_out(book.id):
            line += " (out)"
        if book.reference:
            line += " (reference)"
        print(line, file=out)


def books_command(args, out):
    words = list(args)
    sort, available = None, None
    i = 0
    while i < len(words):
        if words[i] == "--sort":
            sort = words[i + 1] if i + 1 < len(words) else ""
            i += 2
        elif words[i] == "--available":
            available = "yes"
            i += 1
        else:
            print("unknown option: %s" % words[i], file=out)
            return 1
    try:
        books = models.select_books(sort=sort, available=available)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print_books(books, out)


def search_command(args, out):
    text = " ".join(args)
    if not text:
        print("search needs words: search WORDS...", file=out)
        return 1
    books = models.select_books(text=text)
    if not books:
        print("no books found", file=out)
        return 0
    print_books(books, out)


def authors_command(args, out):
    for author, count in models.authors():
        print("%s  %d" % (author, count), file=out)


def print_member(member, out):
    line = "%d  %s" % (member.id, member.name)
    if member.suspended:
        line += " (suspended)"
    print(line, file=out)


def members_command(args, out):
    for member in models.MEMBERS:
        print_member(member, out)


def set_suspended_command(args, out, suspended):
    """Shared by suspend and unsuspend: args is [ID]."""
    try:
        member_id = int(args[0])
    except (IndexError, ValueError):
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
    for member in models.MEMBERS:
        if member.suspended:
            print("%d  %s" % (member.id, member.name), file=out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def add_book_command(args, out):
    words = list(args)
    isbn = None
    if "--isbn" in words:
        at = words.index("--isbn")
        isbn = words[at + 1] if at + 1 < len(words) else ""
        words[at:at + 2] = []
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def isbn_command(args, out):
    book = models.find_book_by_isbn(" ".join(args))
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


def references_command(args, out):
    books = [book for book in models.BOOKS if book.reference]
    if not books:
        print("no reference books", file=out)
    else:
        print_books(books, out)


def reference_command(args, out):
    return _set_reference_command(args, out, True)


def unreference_command(args, out):
    return _set_reference_command(args, out, False)


def _set_reference_command(args, out, reference):
    body = {}
    if args:
        try:
            body["id"] = int(args[0])
        except ValueError:
            body["id"] = args[0]
    from shelf import routes
    status, data = routes.set_book_reference(
        dict(body, reference=reference), {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    book_id = data["id"]
    ending = "stays in the library" if reference else "can be lent"
    print("book %d %s" % (book_id, ending), file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books: books [--sort title|author] [--available]"),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and their number of books"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER]"),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a suspended member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "reference": (reference_command, "make a book reference-only: reference ID"),
    "unreference": (unreference_command, "make a book lendable: unreference ID"),
    "references": (references_command, "list the reference books"),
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
