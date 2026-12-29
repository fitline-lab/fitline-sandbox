"""The command line: python3 -m shelf.cli <command>."""

import sys
from datetime import date

from shelf import config, models


def book_line(book):
    return "%d  %s, by %s" % (book.id, book.title, book.author)


def print_books(books, out):
    for book in books:
        print(book_line(book), file=out)


def rate_command(args, out):
    if len(args) != 2:
        print("usage: rate BOOK_ID STARS", file=out)
        return 2
    try:
        book_id = int(args[0])
    except ValueError:
        book_id = None
    try:
        stars = int(args[1])
    except ValueError:
        stars = None
    try:
        book = models.rate_book(book_id, stars)
    except (ValueError, LookupError) as err:
        print(str(err), file=out)
        return 1
    print("book %d rated %.1f" % (book.id, models.average_rating(book.id)), file=out)


def print_rated_books(books, out):
    """Like print_books, with " *<rating>" after the line of a rated book."""
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        rating = models.average_rating(book.id)
        if rating is not None:
            line += " *%.1f" % rating
        print(line, file=out)


def top_command(args, out):
    rated = [b for b in models.BOOKS if models.average_rating(b.id) is not None]
    if not rated:
        print("no rated books", file=out)
        return
    rated.sort(key=lambda b: (-models.average_rating(b.id), b.id))
    print_rated_books(rated[:config.TOP_COUNT], out)


def books_command(args, out):
    books = list(models.BOOKS)
    print_rated_books(books, out)


def members_command(args, out):
    for member in models.MEMBERS:
        line = "%d  %s" % (member.id, member.name)
        if member.suspended:
            line += " (suspended)"
        print(line, file=out)


def suspended_command(args, out):
    for member in models.MEMBERS:
        if member.suspended:
            print("%d  %s" % (member.id, member.name), file=out)


def set_suspended(args, out, suspended):
    """Suspend or unsuspend the member whose id is args[0]. Return the exit code."""
    if not args:
        print("not changed: id is needed", file=out)
        return 1
    try:
        member_id = int(args[0])
    except ValueError:
        member_id = None
    member = models.suspend_member(member_id, suspended)
    if member is None:
        print("no such member", file=out)
        return 1
    if suspended:
        print("member %d suspended" % member.id, file=out)
    else:
        print("member %d can borrow again" % member.id, file=out)


def suspend_command(args, out):
    return set_suspended(args, out, True)


def unsuspend_command(args, out):
    return set_suspended(args, out, False)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def overdue_command(args, out):
    try:
        on = models.parse_date(args[0]) if args else date.today()
    except ValueError as err:
        print(str(err), file=out)
        return 1
    late = models.overdue(on)
    if not late:
        print("nothing is overdue", file=out)
    for loan, days_late in late:
        print("book %d  member %d  due %s  %d days late"
              % (loan.book_id, loan.member_id, loan.due.isoformat(), days_late), file=out)


def renew_command(args, out):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        print("usage: renew BOOK_ID", file=out)
        return 1
    try:
        loan = models.renew(book_id)
    except (models.NotOut, models.NoRenewalsLeft) as err:
        print(str(err), file=out)
        return 1
    print("due %s" % loan.due.isoformat(), file=out)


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
    book = models.find_isbn(args[0] if args else "")
    if book is None:
        print("no such book", file=out)
        return 1
    print(book_line(book), file=out)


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
    "rate": (rate_command, "rate a book: rate BOOK_ID STARS"),
    "top": (top_command, "list the best rated books"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE], DATE is YYYY-MM-DD and today by default"),
    "renew": (renew_command, "renew a loan for LOAN_DAYS more days: renew BOOK_ID"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER]"),
    "isbn": (isbn_command, "find a book by isbn: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "suspend": (suspend_command, "suspend a member so they cannot borrow: suspend ID"),
    "unsuspend": (unsuspend_command, "let a suspended member borrow again: unsuspend ID"),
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
