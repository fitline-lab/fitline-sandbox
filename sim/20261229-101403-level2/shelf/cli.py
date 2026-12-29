"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models
from shelf import routes


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        if models.book_is_out(book):
            line += " (out)"
        if book.reference:
            line += " (reference)"
        print(line, file=out)


def books_command(args, out):
    sort, available = None, None
    args = list(args)
    while args:
        word = args.pop(0)
        if word == "--sort" or word.startswith("--sort="):
            if word == "--sort":
                sort = args.pop(0) if args else None
            else:
                sort = word[len("--sort="):]
            if sort not in ("title", "author"):
                print("sort must be title or author", file=out)
                return 1
        elif word == "--available":
            available = True
        else:
            print("unknown option: %s" % word, file=out)
            return 1
    print_books(models.select_books(sort=sort, available=available), out)


def search_command(args, out):
    books = models.select_books(text=" ".join(args))
    if not books:
        print("no books found", file=out)
        return 0
    print_books(books, out)


def authors_command(args, out):
    for author, count in models.authors():
        print("%s  %d" % (author, count), file=out)


def members_command(args, out):
    for member in models.MEMBERS:
        line = "%d  %s" % (member.id, member.name)
        if member.suspended:
            line += " (suspended)"
        print(line, file=out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def references_command(args, out):
    if not models.REFERENCE_BOOKS:
        print("no reference books", file=out)
    else:
        print_books(models.REFERENCE_BOOKS, out)


def reference_command(args, out):
    value = args[0] if args else None
    try:
        value = int(value) if value is not None else None
    except ValueError:
        pass
    status, data = routes.set_book_reference({"id": value}, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("book %d stays in the library" % value, file=out)


def unreference_command(args, out):
    value = args[0] if args else None
    try:
        value = int(value) if value is not None else None
    except ValueError:
        pass
    status, data = routes.set_book_reference(
        {"id": value, "reference": False}, {}
    )
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("book %d can be lent" % value, file=out)


def add_book_command(args, out):
    words = list(args)
    isbn = None
    if "--isbn" in words:
        index = words.index("--isbn")
        isbn = words[index + 1] if index + 1 < len(words) else ""
        del words[index:index + 2]
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def isbn_command(args, out):
    book = models.find_isbn(" ".join(args))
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


def find_member_arg(args):
    """The member whose id is the first argument, or None."""
    try:
        return models.find_member(int(args[0]))
    except (IndexError, ValueError):
        return None


def set_suspended_command(args, out, suspended):
    member = find_member_arg(args)
    if member is None:
        print("no such member", file=out)
        return 1
    member.suspended = suspended
    if suspended:
        print("member %d suspended" % member.id, file=out)
    else:
        print("member %d can borrow again" % member.id, file=out)


def suspend_command(args, out):
    if not args:
        print("usage: suspend ID", file=out)
        return 2
    return set_suspended_command(args, out, True)


def unsuspend_command(args, out):
    if not args:
        print("usage: unsuspend ID", file=out)
        return 2
    return set_suspended_command(args, out, False)


def suspended_command(args, out):
    for member in sorted(models.MEMBERS, key=lambda m: m.id):
        if member.suspended:
            print("%d  %s" % (member.id, member.name), file=out)


def overdue_command(args, out):
    try:
        on = models.parse_date(args[0]) if args else models.today()
    except ValueError as err:
        print(str(err), file=out)
        return 1
    late = models.overdue(on)
    if not late:
        print("nothing is overdue", file=out)
        return 0
    for loan in late:
        print("book %d  member %d  due %s  %d days late" % (
            loan.book_id, loan.member_id, loan.due.isoformat(), (on - loan.due).days,
        ), file=out)


def renew_command(args, out):
    if not args:
        print("book id is needed", file=out)
        return 1
    try:
        book_id = int(args[0])
    except ValueError:
        print("book id must be a number", file=out)
        return 1
    try:
        loan = models.renew(book_id)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("due %s" % loan.due.isoformat(), file=out)


def as_number(text):
    """The number that text spells, or None."""
    try:
        return int(text)
    except ValueError:
        return None


def holds_command(args, out):
    if not args:
        print("usage: holds BOOK_ID", file=out)
        return 2
    book = models.find_book(as_number(args[0]))
    if book is None:
        print("no such book", file=out)
        return 1
    queue = models.holds_of(book.id)
    if not queue:
        print("no holds", file=out)
        return 0
    for position, hold in enumerate(queue, start=1):
        print("%d  member %d" % (position, hold.member_id), file=out)


def hold_command(args, out):
    if len(args) < 2:
        print("usage: hold BOOK_ID MEMBER_ID", file=out)
        return 2
    try:
        hold = models.place_hold(as_number(args[0]), as_number(args[1]))
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("hold %d" % models.hold_position(hold.book_id, hold.member_id), file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command,
              "list the books: books [--sort title|author] [--available]"),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and their number of books"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER]"),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "suspend": (suspend_command, "suspend a member so they cannot borrow: suspend ID"),
    "unsuspend": (unsuspend_command, "let a suspended member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE], DATE is YYYY-MM-DD, default today"),
    "renew": (renew_command, "renew a loan for another loan period: renew BOOK_ID"),
    "reference": (reference_command, "keep a book in the library: reference ID"),
    "unreference": (unreference_command, "make a book lendable: unreference ID"),
    "references": (references_command, "list the reference books"),
    "holds": (holds_command, "list the holds on a book, the next first: holds BOOK_ID"),
    "hold": (hold_command, "wait for a book that is out: hold BOOK_ID MEMBER_ID"),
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
