"""The command line: python3 -m shelf.cli <command>."""

import sys
from datetime import date

from shelf import config, models
from shelf import routes


def split_tag_options(args):
    """Split the arguments into the words and the values of the --tag options.

    A --tag with no value after it gives the value "".
    """
    words, tags = [], []
    args = list(args)
    i = 0
    while i < len(args):
        if args[i] == "--tag":
            tags.append(args[i + 1] if i + 1 < len(args) else "")
            i += 2
        else:
            words.append(args[i])
            i += 1
    return words, tags


def book_line(book):
    line = "%d  %s, by %s" % (book.id, book.title, book.author)
    if book.damage is not None:
        line += " (damaged)"
    if book.tags:
        line += " [%s]" % ", ".join(book.tags)
    if models.is_out(book.id):
        line += " (out)"
    return line


def print_books(books, out):
    for book in books:
        line = book_line(book)
        if book.reference:
            line += " (reference)"
        print(line, file=out)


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
        line = book_line(book)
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
    sort, available, tag = None, None, None
    args = list(args)
    while args:
        word = args.pop(0)
        if word == "--sort":
            sort = args.pop(0) if args else ""
        elif word == "--available":
            available = "yes"
        elif word == "--tag":
            tag = args.pop(0) if args else ""
        else:
            print("unknown option: %s" % word, file=out)
            return 1
    try:
        books = models.find_books(sort=sort, available=available)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    if tag is not None:
        if not tag:
            print("usage: books [--tag WORD]", file=out)
            return 2
        wanted = {b.id for b in models.books_with_tag(tag)}
        books = [b for b in books if b.id in wanted]
    print_rated_books(books, out)


def search_command(args, out):
    books = models.find_books(q=" ".join(args))
    if not books:
        print("no books found", file=out)
    print_books(books, out)


def authors_command(args, out):
    for name, count in models.authors():
        print("%s  %d" % (name, count), file=out)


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


def references_command(args, out):
    books = [book for book in models.BOOKS if book.reference]
    if not books:
        print("no reference books", file=out)
    else:
        print_books(books, out)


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


def fines_command(args, out):
    owing = models.members_who_owe()
    if not owing:
        print("no fines", file=out)
    for member in owing:
        print("%d  %s  %d" % (member.id, member.name, member.owes), file=out)


def pay_command(args, out):
    """Take AMOUNT cents off the debt of MEMBER_ID, and print what is left."""
    try:
        member_id = int(args[0]) if len(args) > 0 else None
    except ValueError:
        member_id = None
    try:
        amount = int(args[1]) if len(args) > 1 else None
    except ValueError:
        amount = None
    try:
        member = models.pay(member_id, amount)
    except (ValueError, LookupError) as err:
        print(str(err), file=out)
        return 1
    print("member %d owes %d" % (member.id, member.owes), file=out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def log_command(args, out):
    kind = None
    if args:
        kind = args[0]
        if kind not in models.LOG_KINDS:
            print("kind must be books, members or loans", file=out)
            return 1
    entries = models.log_entries(kind)
    if not entries:
        print("the log is empty", file=out)
        return
    for entry in entries:
        print("%d  %s" % (entry.number, entry.what), file=out)


def clear_log_command(args, out):
    print("cleared %d entries" % models.clear_log(), file=out)


def tags_command(args, out):
    for tag, count in models.tag_counts():
        print("%s  %d" % (tag, count), file=out)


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


def reference_command(args, out):
    return _change_reference(args, out, True)


def unreference_command(args, out):
    return _change_reference(args, out, False)


def _change_reference(args, out, reference):
    try:
        book_id = int(args[0]) if args else None
    except ValueError:
        book_id = None
    status, data = routes.set_reference({"id": book_id, "reference": reference}, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    if reference:
        print("book %d stays in the library" % book_id, file=out)
    else:
        print("book %d can be lent" % book_id, file=out)


def add_book_command(args, out):
    isbn = None
    rest = list(args)
    if "--isbn" in rest:
        index = rest.index("--isbn")
        isbn = rest[index + 1] if index + 1 < len(rest) else ""
        del rest[index:index + 2]
    words, tags = split_tag_options(rest)
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn, tags=tags)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def remove_book_command(args, out):
    from shelf import server  # local, so the routes are used as the HTTP interface answers

    status, data = server.dispatch("POST", "/books/remove", {"id": int_arg(args, 0)})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("removed book %d" % data["id"], file=out)


def rename_book_command(args, out):
    from shelf import server  # local, so the routes are used as the HTTP interface answers

    body = {"id": int_arg(args, 0), "title": " ".join(args[1:])}
    status, data = server.dispatch("POST", "/books/update", body)
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("renamed book %d" % data["id"], file=out)


def isbn_command(args, out):
    book = models.find_isbn(args[0] if args else "")
    if book is None:
        print("no such book", file=out)
        return 1
    print(book_line(book), file=out)


def damaged_command(args, out):
    books = [book for book in models.BOOKS if book.damage is not None]
    if not books:
        print("no damaged books", file=out)
    else:
        print_books(books, out)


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


def add_member_command(args, out):
    args = list(args)
    email = None
    if "--email" in args:
        option = args.index("--email")
        email = args[option + 1] if option + 1 < len(args) else None
        del args[option:option + 2]
    try:
        member = models.add_member(" ".join(args), email)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


def int_arg(args, index):
    """The argument at index as a number, or None when it is missing or not a number."""
    try:
        return int(args[index])
    except (IndexError, ValueError):
        return None


def holds_command(args, out):
    book = models.find_book(int_arg(args, 0))
    if book is None:
        print("no such book", file=out)
        return 1
    queue = models.holds_for(book.id)
    if not queue:
        print("no holds", file=out)
        return 0
    for position, hold in enumerate(queue, 1):
        print("%d  member %d" % (position, hold.member_id), file=out)


def hold_command(args, out):
    from shelf import server  # local, so the routes are used as the HTTP interface answers

    body = {"book_id": int_arg(args, 0), "member_id": int_arg(args, 1)}
    status, data = server.dispatch("POST", "/holds", body)
    if status != 201:
        print(data["error"], file=out)
        return 1
    print("hold %d" % data["position"], file=out)


def email_command(args, out):
    member_id = int(args[0]) if args and args[0].isdigit() else None
    email = args[1] if len(args) > 1 else None
    member = models.find_member(member_id)
    if member is None:
        print("no such member", file=out)
        return 1
    try:
        models.set_member_email(member, email)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("member %d has email %s" % (member.id, member.email), file=out)


def history_command(args, out):
    try:
        member_id = int(args[0])
    except (IndexError, ValueError):
        print("usage: history MEMBER_ID", file=out)
        return 1
    if models.find_member(member_id) is None:
        print("no such member", file=out)
        return 1
    for entry in models.history(member_id=member_id):
        if entry.returned is not None:
            end = "returned %s" % entry.returned.isoformat()
        else:
            end = "still out"
        print("%s  book %d  %s" % (entry.lent.isoformat(), entry.book_id, end), file=out)


def stats_command(args, out):
    print("books %d  members %d  loans %d  returns %d"
          % (len(models.BOOKS), len(models.MEMBERS), len(models.LOANS), models.returns_count()),
          file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "history": (history_command, "list the loans of a member, latest first: history MEMBER_ID"),
    "stats": (stats_command, "count the books, members, loans and returns"),
    "log": (log_command, "show the log, newest first: log [books|members|loans]"),
    "clear-log": (clear_log_command, "empty the log"),
    "books": (books_command, "list the books: books [--sort title|author] [--available] [--tag WORD]"),
    "search": (search_command, "find the books whose title or author has WORDS: search WORDS..."),
    "authors": (authors_command, "list the authors and their number of books"),
    "rate": (rate_command, "rate a book: rate BOOK_ID STARS"),
    "top": (top_command, "list the best rated books"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "tags": (tags_command, "list the tags and how many books have each"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE], DATE is YYYY-MM-DD and today by default"),
    "renew": (renew_command, "renew a loan for LOAN_DAYS more days: renew BOOK_ID"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]..."),
    "remove-book": (remove_book_command, "remove a book that is not out: remove-book BOOK_ID"),
    "rename-book": (rename_book_command, "change the title of a book: rename-book BOOK_ID TITLE..."),
    "isbn": (isbn_command, "find a book by isbn: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "reference": (reference_command, "make a book reference-only: reference ID"),
    "unreference": (unreference_command, "make a book lendable: unreference ID"),
    "references": (references_command, "list the reference books"),
    "email": (email_command, "set a member email: email MEMBER_ID ADDRESS"),
    "damaged": (damaged_command, "list damaged books"),
    "repair": (repair_command, "repair a book: repair ID"),
    "suspend": (suspend_command, "suspend a member so they cannot borrow: suspend ID"),
    "unsuspend": (unsuspend_command, "let a suspended member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "fines": (fines_command, "list the members who owe money, the most first"),
    "pay": (pay_command, "take money off a member's fine: pay MEMBER_ID AMOUNT, AMOUNT in cents"),
    "holds": (holds_command, "list the holds on a book: holds BOOK_ID"),
    "hold": (hold_command, "put a member on hold for a book: hold BOOK_ID MEMBER_ID"),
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
