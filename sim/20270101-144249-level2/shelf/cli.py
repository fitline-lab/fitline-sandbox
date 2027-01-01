"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import config, models, server


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        rating = models.rating_of(book.id)
        if rating is not None:
            line += " *%.1f" % rating
        if models.is_out(book):
            line += " (out)"
        print(line, file=out)


def books_command(args, out):
    sort, available = None, None
    words = list(args)
    while words:
        word = words.pop(0)
        if word == "--available":
            available = True
        elif word == "--sort":
            sort = words.pop(0) if words else None
            if sort not in models.SORTS:
                print("sort must be title or author", file=out)
                return 1
        else:
            print("unknown option: %s" % word, file=out)
            return 2
    print_books(models.find_books(None, sort, available), out)


def search_command(args, out):
    books = models.find_books(" ".join(args))
    if not books:
        print("no books found", file=out)
        return
    print_books(books, out)


def authors_command(args, out):
    for author, count in models.authors():
        print("%s  %d" % (author, count), file=out)


def rate_command(args, out):
    if len(args) != 2:
        print("usage: rate BOOK_ID STARS", file=out)
        return 1
    try:
        book_id = int(args[0])
    except ValueError:
        book_id = None  # no book has this id
    try:
        stars = int(args[1])
    except ValueError:
        stars = args[1]  # not a number: the store says so
    try:
        book = models.rate_book(book_id, stars)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("book %d rated %.1f" % (book.id, models.rating_of(book.id)), file=out)


def top_command(args, out):
    books = models.top_books(config.TOP_COUNT)
    if not books:
        print("no rated books", file=out)
        return
    print_books(books, out)


def members_command(args, out):
    for member in models.MEMBERS:
        line = "%d  %s" % (member.id, member.name)
        if member.email:
            line += " <%s>" % member.email
        if member.suspended:
            line += " (suspended)"
        if member.owes > 0:
            line += " owes %d" % member.owes
        print(line, file=out)


def fines_command(args, out):
    owing = models.fines()
    if not owing:
        print("no fines", file=out)
        return
    for member in owing:
        print("%d  %s  %d" % (member.id, member.name, member.owes), file=out)


def pay_command(args, out):
    if len(args) != 2:
        print("usage: pay MEMBER_ID AMOUNT", file=out)
        return 1
    try:
        member_id = int(args[0])
    except ValueError:
        member_id = args[0]  # not a number: the store says there is no such member
    try:
        amount = int(args[1])
    except ValueError:
        amount = args[1]  # not a number: the store says so
    status, data = server.dispatch(
        "POST", "/payments", {"member_id": member_id, "amount": amount})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("member %d owes %d" % (data["id"], data["owes"]), file=out)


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
        if suspended:
            print("member %d suspended" % member.id, file=out)
        else:
            print("member %d can borrow again" % member.id, file=out)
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
        print("book %d  member %d  due %s  %d days late"
              % (loan.book_id, loan.member_id, loan.due, days), file=out)
    return 0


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
    return 0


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
    member_id = int(args[0]) if args else None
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
    "books": (
        books_command,
        "list the books: books [--sort title|author] [--available]",
    ),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and how many books each has"),
    "rate": (rate_command, "rate a book: rate BOOK_ID STARS"),
    "top": (top_command, "list the best rated books"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE]"),
    "renew": (renew_command, "renew a loan, moving its due day later: renew BOOK_ID"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER]"),
    "add-member": (add_member_command, "add a member: add-member NAME... [--email ADDRESS]"),
    "email": (email_command, "set a member email: email MEMBER_ID ADDRESS"),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "suspend": (set_suspended_command(True), "suspend a member: suspend ID"),
    "unsuspend": (set_suspended_command(False), "let a suspended member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "fines": (fines_command, "list the members who owe money, the most first"),
    "pay": (pay_command, "pay off part of a fine: pay MEMBER_ID AMOUNT"),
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
