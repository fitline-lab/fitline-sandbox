"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import config, models


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        print(line, file=out)


def books_command(args, out):
    books = list(models.BOOKS)
    print_books(books, out)


def members_command(args, out):
    for member in models.MEMBERS:
        line = "%d  %s" % (member.id, member.name)
        if member.suspended:
            line += " (suspended)"
        print(line, file=out)


def suspended_command(args, out):
    for member in sorted(models.MEMBERS, key=lambda m: m.id):
        if member.suspended:
            print("%d  %s" % (member.id, member.name), file=out)


def set_suspended_command(args, out, suspended):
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


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def add_book_command(args, out):
    words = list(args)
    isbn = None
    if "--isbn" in words:
        index = words.index("--isbn")
        isbn = words[index + 1] if index + 1 < len(words) else ""
        words[index:index + 2] = []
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


def overdue_command(args, out):
    on = args[0] if args else models.today_text()
    try:
        on = models.parse_date(on).isoformat()
    except ValueError as err:
        print(str(err), file=out)
        return 1
    late = models.overdue_loans(on)
    if not late:
        print("nothing is overdue", file=out)
    for loan in late:
        print("book %d  member %d  due %s  %d days late"
              % (loan.book_id, loan.member_id, loan.due, models.days_late(loan, on)), file=out)


def renew_command(args, out):
    if not args:
        print("usage: renew BOOK_ID", file=out)
        return 1
    try:
        book_id = int(args[0])
    except ValueError:
        print("book id must be a number", file=out)
        return 1
    loan = models.find_loan(book_id)
    if loan is None:
        print("the book is not out", file=out)
        return 1
    if loan.renewals >= config.MAX_RENEWALS:
        print("no renewals left", file=out)
        return 1
    loan = models.renew(book_id)
    print("due %s" % loan.due, file=out)


def holds_command(args, out):
    if not args:
        print("usage: holds BOOK_ID", file=out)
        return 1
    try:
        book_id = int(args[0])
    except ValueError:
        print("no such book", file=out)
        return 1
    if models.find_book(book_id) is None:
        print("no such book", file=out)
        return 1
    queue = models.holds_for(book_id)
    if not queue:
        print("no holds", file=out)
    for position, hold in enumerate(queue, 1):
        print("%d  member %d" % (position, hold.member_id), file=out)


def hold_command(args, out):
    if len(args) < 2:
        print("usage: hold BOOK_ID MEMBER_ID", file=out)
        return 1
    try:
        book_id, member_id = int(args[0]), int(args[1])
    except ValueError:
        print("book id and member id must be numbers", file=out)
        return 1
    problem = models.hold_error(book_id, member_id)
    if problem is not None:
        print(problem[1], file=out)
        return 1
    position = models.add_hold(book_id, member_id)
    print("hold %d" % position, file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER]"),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE]"),
    "renew": (renew_command, "renew a loan: renew BOOK_ID"),
    "holds": (holds_command, "list the holds on a book: holds BOOK_ID"),
    "hold": (hold_command, "put a member on the hold queue of a book: hold BOOK_ID MEMBER_ID"),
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
