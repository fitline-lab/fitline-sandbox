"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import config, models, routes


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        rating = models.rating_of(book.id)[0]
        if rating is not None:
            line += " *%.1f" % rating
        if models.is_out(book.id):
            line += " (out)"
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
        print(line, file=out)


def split_tags(args):
    """Split the arguments into the plain words and the words given with --tag."""
    words, tags = [], []
    rest = iter(args)
    for arg in rest:
        if arg == "--tag":
            tags.append(next(rest, ""))  # a missing word is an empty tag
        else:
            words.append(arg)
    return words, tags


def parse_book_options(args):
    """Read --sort VALUE (or --sort=VALUE) and --available from args. Return (sort, available)."""
    sort, available = None, None
    args = list(args)
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--sort":
            sort = args[i + 1] if i + 1 < len(args) else ""
            i += 2
            continue
        if arg.startswith("--sort="):
            sort = arg[len("--sort="):]
        elif arg == "--available":
            available = "yes"
        i += 1
    return sort, available


def books_command(args, out):
    sort, available = parse_book_options(args)
    _, tags = split_tags(args)
    try:
        books = models.select_books(list(models.BOOKS), sort=sort, available=available)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    for tag in tags:
        books = models.books_with_tag(tag, books)
    print_books(books, out)


def rate_command(args, out):
    if len(args) != 2:
        print("usage: rate BOOK_ID STARS", file=out)
        return 1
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
    except (LookupError, ValueError) as err:
        print(err, file=out)
        return 1
    print("book %d rated %.1f" % (book.id, models.rating_of(book.id)[0]), file=out)


def top_command(args, out):
    books = models.top_books(config.TOP_COUNT)
    if not books:
        print("no rated books", file=out)
    print_books(books, out)


def tags_command(args, out):
    for tag, count in models.tag_counts():
        print("%s  %d" % (tag, count), file=out)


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
    debtors = models.debtors()
    if not debtors:
        print("no fines", file=out)
    for member in debtors:
        print("%d  %s  %d" % (member.id, member.name, member.owes), file=out)


def pay_command(args, out):
    status, data = routes.create_payment(
        {"member_id": int_arg(args, 0), "amount": int_arg(args, 1)}, {}
    )
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("member %d owes %d" % (data["id"], data["owes"]), file=out)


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
    models.set_suspended(member, suspended)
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
    words, tags = split_tags(args)
    isbn = None
    if "--isbn" in words:
        index = words.index("--isbn")
        isbn = words[index + 1] if index + 1 < len(words) else ""
        words[index:index + 2] = []
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn, tags)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    models.log("added book %d" % book.id)
    print("added book %d" % book.id, file=out)


def isbn_command(args, out):
    book = models.find_book_by_isbn(args[0] if args else None)
    if book is None:
        print("no such book", file=out)
        return 1
    print_books([book], out)


def email_command(args, out):
    member_id = int(args[0]) if args and args[0].isdigit() else None
    email = args[1] if len(args) > 1 else None
    if models.find_member(member_id) is None:
        print("no such member", file=out)
        return 1
    try:
        member = models.set_member_email(member_id, email)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("member %d has email %s" % (member.id, member.email), file=out)


def int_arg(args, index):
    """The argument at index as a number, or None."""
    try:
        return int(args[index])
    except (IndexError, ValueError):
        return None


def holds_command(args, out):
    book_id = int_arg(args, 0)
    if models.find_book(book_id) is None:
        print("no such book", file=out)
        return 1
    queue = models.holds_for(book_id)
    if not queue:
        print("no holds", file=out)
    for position, hold in enumerate(queue, 1):
        print("%d  member %d" % (position, hold.member_id), file=out)


def hold_command(args, out):
    status, data = routes.create_hold(
        {"book_id": int_arg(args, 0), "member_id": int_arg(args, 1)}, {}
    )
    if status != 201:
        print(data["error"], file=out)
        return 1
    print("hold %d" % data["position"], file=out)


def add_member_command(args, out):
    args = list(args)
    email = None
    if "--email" in args:
        position = args.index("--email")
        if position + 1 < len(args):
            email = args[position + 1]
            del args[position:position + 2]
        else:
            del args[position:]
    try:
        member = models.add_member(" ".join(args), email)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    models.log("added member %d" % member.id)
    print("added member %d" % member.id, file=out)


def overdue_command(args, out):
    try:
        on = models.parse_date(args[0]) if args else None
    except ValueError as err:
        print(str(err), file=out)
        return 1
    late = models.overdue(on)
    if not late:
        print("nothing is overdue", file=out)
        return 0
    for loan, days in late:
        print("book %d  member %d  due %s  %d days late"
              % (loan.book_id, loan.member_id, loan.due.isoformat(), days), file=out)


def renew_command(args, out):
    if len(args) != 1 or not args[0].isdigit():
        print("usage: python3 -m shelf.cli renew BOOK_ID", file=out)
        return 1
    try:
        loan = models.renew(int(args[0]))
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("due %s" % loan.due.isoformat(), file=out)


def history_command(args, out):
    member = find_member_arg(args)
    if member is None:
        print("no such member", file=out)
        return 1
    for loan in models.history(member_id=member.id):
        if loan.returned is None:
            end = "still out"
        else:
            end = "returned %s" % loan.returned.isoformat()
        print("%s  book %d  %s" % (loan.lent.isoformat(), loan.book_id, end), file=out)


def stats_command(args, out):
    print("books %d  members %d  loans %d  returns %d" % (
        len(models.BOOKS), len(models.MEMBERS), len(models.LOANS), models.count_returns()
    ), file=out)


def references_command(args, out):
    books = [book for book in models.BOOKS if book.reference]
    if not books:
        print("no reference books", file=out)
    else:
        for book in books:
            line = "%d  %s, by %s (reference)" % (book.id, book.title, book.author)
            print(line, file=out)


def reference_command(args, out):
    return change_reference_command(args, out, True)


def unreference_command(args, out):
    return change_reference_command(args, out, False)


def change_reference_command(args, out, reference):
    if not args:
        print("id is needed", file=out)
        return 1
    try:
        book_id = int(args[0])
    except ValueError:
        print("no such book", file=out)
        return 1
    try:
        models.set_reference(book_id, reference)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    if reference:
        print("book %d stays in the library" % book_id, file=out)
    else:
        print("book %d can be lent" % book_id, file=out)


def log_command(args, out):
    kind = args[0] if args else None
    if kind is not None and kind not in ("books", "members", "loans"):
        print("kind must be books, members or loans", file=out)
        return 1
    entries = list(reversed(models.LOG))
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
        for entry in entries:
            print("%d  %s" % (entry.number, entry.what), file=out)


def clear_log_command(args, out):
    count = len(models.LOG)
    models.LOG.clear()
    print("cleared %d entries" % count, file=out)


def search_command(args, out):
    books = models.select_books(list(models.BOOKS), q=" ".join(args))
    if not books:
        print("no books found", file=out)
        return 0
    print_books(books, out)


def remove_book_command(args, out):
    book_id = int_arg(args, 0)
    if book_id is None:
        print("no such book", file=out)
        return 1
    status, data = routes.remove_book({"id": book_id}, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("removed book %d" % book_id, file=out)


def rename_book_command(args, out):
    book_id = int_arg(args, 0)
    if book_id is None:
        print("no such book", file=out)
        return 1
    status, data = routes.update_book({"id": book_id, "title": " ".join(args[1:])}, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("renamed book %d" % book_id, file=out)


def authors_command(args, out):
    for author, count in models.authors():
        print("%s  %d" % (author, count), file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "history": (history_command, "list a member's loans, latest first: history MEMBER_ID"),
    "stats": (stats_command, "show the number of books, members, loans and returns"),
    "log": (log_command, "show the log: log [books|members|loans]"),
    "clear-log": (clear_log_command, "clear the log"),
    "references": (references_command, "list the reference books"),
    "books": (
        books_command,
        "list the books: books [--sort title|author] [--available] [--tag WORD]",
    ),
    "rate": (rate_command, "rate a book: rate BOOK_ID STARS"),
    "top": (top_command, "list the top rated books"),
    "members": (members_command, "list the members"),
    "email": (email_command, "set a member email: email MEMBER_ID ADDRESS"),
    "loans": (loans_command, "list the books that are out"),
    "tags": (tags_command, "list the tags in use and how many books have each"),
    "add-book": (
        add_book_command,
        "add a book: add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]",
    ),
    "isbn": (isbn_command, "find a book by isbn: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and how many books each has"),
    "reference": (reference_command, "make a book reference-only: reference ID"),
    "unreference": (unreference_command, "make a book lendable: unreference ID"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a suspended member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "fines": (fines_command, "list the members who owe money, the most first"),
    "pay": (pay_command, "take money off a member's fines: pay MEMBER_ID AMOUNT (in cents)"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE], DATE is YYYY-MM-DD, today by default"),
    "renew": (renew_command, "renew a loan, adding LOAN_DAYS to its due day: renew BOOK_ID"),
    "holds": (holds_command, "list the holds on a book: holds BOOK_ID"),
    "hold": (hold_command, "put a member on hold for a book: hold BOOK_ID MEMBER_ID"),
    "remove-book": (remove_book_command, "remove a book from the library: remove-book ID"),
    "rename-book": (rename_book_command, "change a book's title: rename-book ID TITLE..."),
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
