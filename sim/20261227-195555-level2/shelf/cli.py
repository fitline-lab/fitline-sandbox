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
    books = [book for book in models.BOOKS if book.damage is not None]
    if not books:
        print("no damaged books", file=out)
    else:
        print_books(books, out)


def repair_command(args, out):
    book = models.find_book(int(args[0])) if args else None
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
        if member.email:
            line += " <%s>" % member.email
        print(line, file=out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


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
    words = list(args)
    email = None
    if "--email" in words:
        option = words.index("--email")
        if option + 1 < len(words):
            email = words[option + 1]
        else:
            email = ""
        words = words[:option] + words[option + 2:]
    try:
        member = models.add_member(" ".join(words), email)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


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
    for loan, days in late:
        print("book %d  member %d  due %s  %d days late"
              % (loan.book_id, loan.member_id, loan.due, days), file=out)


def renew_command(args, out):
    if len(args) != 1:
        print("usage: renew BOOK_ID", file=out)
        return 1
    try:
        book_id = int(args[0])
    except ValueError:
        print("the book is not out", file=out)
        return 1
    try:
        loan = models.renew(book_id)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("due %s" % loan.due, file=out)


def email_command(args, out):
    try:
        member_id = int(args[0])
    except (ValueError, IndexError):
        print("no such member", file=out)
        return 1
    member = models.find_member(member_id)
    if member is None:
        print("no such member", file=out)
        return 1
    try:
        models.set_member_email(member, args[1] if len(args) > 1 else None)
    except (ValueError, IndexError) as err:
        print(str(err), file=out)
        return 1
    print("member %d has email %s" % (member.id, member.email), file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER]"),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "damaged": (damaged_command, "list damaged books"),
    "repair": (repair_command, "repair a book: repair ID"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE]"),
    "renew": (renew_command, "renew a loan for LOAN_DAYS more: renew BOOK_ID"),
    "email": (email_command, "set a member email: email MEMBER_ID ADDRESS"),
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
