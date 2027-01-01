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
        if member.email:
            line += " <%s>" % member.email
        if member.suspended:
            line += " (suspended)"
        print(line, file=out)


def set_suspended_command(suspended):
    def command(args, out):
        if not args:
            print("not changed: id is needed", file=out)
            return 1
        try:
            member_id = int(args[0])
        except ValueError:
            member_id = None
        member = models.set_suspended(member_id, suspended)
        if member is None:
            print("no such member", file=out)
            return 1
        message = "suspended" if suspended else "can borrow again"
        print("member %d %s" % (member.id, message), file=out)
    return command


def suspended_command(args, out):
    for member in models.MEMBERS:
        if member.suspended:
            print("%d  %s" % (member.id, member.name), file=out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def overdue_command(args, out):
    try:
        on = models.parse_day(args[0] if args else models.today_text())
    except ValueError as err:
        print(str(err), file=out)
        return 1
    late = models.overdue(on)
    if not late:
        print("nothing is overdue", file=out)
        return 0
    for loan in late:
        days = (on - models.parse_day(loan.due)).days
        print("book %d  member %d  due %s  %d days late" %
              (loan.book_id, loan.member_id, loan.due, days), file=out)


def renew_command(args, out):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        print("book id must be a number", file=out)
        return 1
    try:
        loan = models.renew(book_id)
    except models.NotOut:
        print("the book is not out", file=out)
        return 1
    except models.NoRenewalsLeft:
        print("no renewals left", file=out)
        return 1
    print("due %s" % loan.due, file=out)


def references_command(args, out):
    references = [book for book in models.BOOKS if book.reference]
    if not references:
        print("no reference books", file=out)
    else:
        print_books(references, out)


def _reference_command(args, out, reference):
    try:
        book_id = int(args[0]) if args else None
    except ValueError:
        book_id = args[0]
    book = models.find_book(book_id)
    if book_id is None:
        print("id is needed", file=out)
        return 1
    if book is None:
        print("no such book", file=out)
        return 1
    if reference and models.find_loan(book_id) is not None:
        print("the book is out", file=out)
        return 1
    try:
        models.set_reference(book, reference)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print(
        "book %d %s" % (
            book.id,
            "stays in the library" if reference else "can be lent",
        ),
        file=out,
    )


def reference_command(args, out):
    return _reference_command(args, out, True)


def unreference_command(args, out):
    return _reference_command(args, out, False)


def add_book_command(args, out):
    words = list(args)
    isbn = None
    if "--isbn" in words:
        index = words.index("--isbn")
        isbn = words[index + 1] if index + 1 < len(words) else None
        words[index:index + 2] = []
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def isbn_command(args, out):
    book = models.find_book_by_isbn(args[0] if args else None)
    if book is None:
        print("no such book", file=out)
        return 1
    print_books([book], out)


def add_member_command(args, out):
    args = list(args)
    email = None
    if "--email" in args:
        index = args.index("--email")
        if index + 1 < len(args):
            email = args[index + 1]
        args[index:index + 2] = []
    try:
        member = models.add_member(" ".join(args), email)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


def email_command(args, out):
    try:
        member_id = int(args[0]) if args else None
    except ValueError:
        member_id = None
    member = models.find_member(member_id)
    if member is None:
        print("no such member", file=out)
        return 1
    try:
        models.set_member_email(member, args[1] if len(args) > 1 else None)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("member %d has email %s" % (member.id, member.email), file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE]"),
    "renew": (renew_command, "renew a loan, moving its due day later: renew BOOK_ID"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER]"),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME... [--email ADDRESS]"),
    "email": (email_command, "set a member email: email MEMBER_ID ADDRESS"),
    "references": (references_command, "list the reference books"),
    "reference": (reference_command, "make a book stay in the library: reference ID"),
    "unreference": (unreference_command, "make a book lendable: unreference ID"),
    "suspend": (set_suspended_command(True), "suspend a member: suspend ID"),
    "unsuspend": (set_suspended_command(False), "let a suspended member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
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
