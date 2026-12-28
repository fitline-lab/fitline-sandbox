"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models, routes


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        if book.reference:
            line += " (reference)"
        rating = models.rating_of(book)
        if rating is not None:
            line += " *%.1f" % rating
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
        if book.damage is not None:
            line += " (damaged)"
        if models.is_out(book.id):
            line += " (out)"
        print(line, file=out)


def number(text):
    """The whole number in text, or the text itself when it is not one."""
    try:
        return int(text)
    except ValueError:
        return text


def rate_command(args, out):
    words = list(args)
    if len(words) != 2:
        print("id and stars are needed", file=out)
        return 1
    try:
        book = models.rate(number(words[0]), number(words[1]))
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("book %d rated %.1f" % (book.id, models.rating_of(book)), file=out)


def top_command(args, out):
    books = models.top_books()
    if not books:
        print("no rated books", file=out)
        return 0
    print_books(books, out)


def split_tags(args):
    """Split the arguments into the words and the values of the --tag options."""
    words, tags = [], []
    rest = iter(args)
    for arg in rest:
        if arg == "--tag":
            tags.append(next(rest, ""))
        else:
            words.append(arg)
    return words, tags


def books_command(args, out):
    sort, available = None, None
    i = 0
    while i < len(args):
        if args[i] == "--sort":
            sort = args[i + 1] if i + 1 < len(args) else ""
            i += 2
        elif args[i] == "--available":
            available = True
            i += 1
        elif args[i] == "--tag":
            tag = args[i + 1] if i + 1 < len(args) else ""
            i += 2
        else:
            print("unknown option: %s" % args[i], file=out)
            return 1
    try:
        books = models.select_books(sort=sort, available=available)
        if 'tag' in locals():
            books = [book for book in books if tag.strip().lower() in book.tags]
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print_books(books, out)


def damaged_command(args, out):
    damaged = [b for b in models.BOOKS if b.damage is not None]
    if not damaged:
        print("no damaged books", file=out)
    else:
        print_books(damaged, out)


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


def search_command(args, out):
    books = models.select_books(" ".join(args))
    if not books:
        print("no books found", file=out)
    print_books(books, out)


def tags_command(args, out):
    _, items = routes.list_tags(None, {})
    for item in items:
        print("%s  %d" % (item["tag"], item["books"]), file=out)


def authors_command(args, out):
    for author, count in models.author_counts():
        print("%s  %d" % (author, count), file=out)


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
        return 0
    for member in debtors:
        print("%d  %s  %d" % (member.id, member.name, member.owes), file=out)


def pay_command(args, out):
    # Numbers are read as numbers; anything else is passed on as is, so the
    # route gives the same message for it as it does over HTTP.
    def number(text):
        try:
            return int(text)
        except ValueError:
            return text

    body = {
        "member_id": number(args[0]) if args else None,
        "amount": number(args[1]) if len(args) > 1 else None,
    }
    _, data = routes.create_payment(body, {})
    if "error" in data:
        print(data["error"], file=out)
        return 1
    print("member %d owes %d" % (data["id"], data["owes"]), file=out)


def suspended_command(args, out):
    for member in sorted(models.MEMBERS, key=lambda m: m.id):
        if member.suspended:
            print("%d  %s" % (member.id, member.name), file=out)


def set_suspended(args, suspended, out):
    """Suspend or unsuspend the member named by the first argument."""
    try:
        member = models.find_member(int(args[0]))
    except (IndexError, ValueError):
        member = None
    if member is None:
        print("no such member", file=out)
        return 1
    models.set_suspended(member, suspended)
    if suspended:
        print("member %d suspended" % member.id, file=out)
    else:
        print("member %d can borrow again" % member.id, file=out)


def suspend_command(args, out):
    return set_suspended(args, True, out)


def unsuspend_command(args, out):
    return set_suspended(args, False, out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)

def history_command(args, out):
    try:
        member_id = int(args[0])
    except (IndexError, ValueError):
        member_id = None
    if models.find_member(member_id) is None:
        print("no such member", file=out)
        return 1
    for item in reversed([item for item in models.HISTORY if item.member_id == member_id]):
        ending = "returned %s" % item.returned if item.returned else "still out"
        print("%s  book %d  %s" % (item.lent, item.book_id, ending), file=out)

def stats_command(args, out):
    _, stats = routes.list_stats(None, {})
    print("books %d  members %d  loans %d  returns %d" %
          (stats["books"], stats["members"], stats["loans"], stats["returns"]), file=out)


def add_book_command(args, out):
    words = list(args)
    isbn = None
    tags = []
    while "--isbn" in words or "--tag" in words:
        option = "--isbn" if "--isbn" in words else "--tag"
        i = words.index(option)
        value = words[i + 1] if i + 1 < len(words) else ""
        if option == "--isbn":
            isbn = value
        else:
            tags.append(value)
        del words[i:i + 2]
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn, tags)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def remove_book_command(args, out):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        book_id = None
    try:
        book = models.remove_book(book_id)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    if book is None:
        print("no such book", file=out)
        return 1
    print("removed book %d" % book.id, file=out)


def rename_book_command(args, out):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        book_id = None
    title = " ".join(args[1:])
    if models.find_book(book_id) is None:
        print("no such book", file=out)
        return 1
    try:
        book = models.update_book(book_id, {"title": title})
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("renamed book %d" % book.id, file=out)


def isbn_command(args, out):
    book = models.find_isbn(args[0] if args else None)
    if book is None:
        print("no such book", file=out)
        return 1
    print_books([book], out)


def _number(args, i):
    """The argument at i as a number, or None when it is missing or not one."""
    try:
        return int(args[i])
    except (IndexError, ValueError):
        return None


def holds_command(args, out):
    book = models.find_book(_number(args, 0))
    if book is None:
        print("no such book", file=out)
        return 1
    queue = models.holds_for(book.id)
    if not queue:
        print("no holds", file=out)
    for position, hold in enumerate(queue, 1):
        print("%d  member %d" % (position, hold.member_id), file=out)


def hold_command(args, out):
    body = {"book_id": _number(args, 0), "member_id": _number(args, 1)}
    status, data = routes.create_hold(body, {})
    if status != 201:
        print(data["error"], file=out)
        return 1
    print("hold %d" % data["position"], file=out)


def add_member_command(args, out):
    words = list(args)
    email = None
    if "--email" in words:
        index = words.index("--email")
        email = words[index + 1] if index + 1 < len(words) else ""
        del words[index:index + 2]
    try:
        member = models.add_member(" ".join(words), email)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


def reference_command(args, out):
    book_id = _command_id(args)
    status, data = routes.set_book_reference({"id": book_id}, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("book %d stays in the library" % data["id"], file=out)


def unreference_command(args, out):
    book_id = _command_id(args)
    status, data = routes.set_book_reference(
        {"id": book_id, "reference": False}, {}
    )
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("book %d can be lent" % data["id"], file=out)


def _command_id(args):
    if not args:
        return None
    try:
        return int(args[0])
    except ValueError:
        return args[0]


def references_command(args, out):
    books = models.reference_books()
    if not books:
        print("no reference books", file=out)
        return
    print_books(books, out)


def log_command(args, out):
    kind = args[0] if args else None
    if kind is not None and kind not in models.LOG_KINDS:
        print("kind must be books, members or loans", file=out)
        return 1
    entries = models.log_entries(kind)
    if not entries:
        print("the log is empty", file=out)
    for entry in entries:
        print("%d  %s" % (entry.number, entry.what), file=out)


def clear_log_command(args, out):
    count = models.clear_log()
    print("cleared %d entries" % count, file=out)


def overdue_command(args, out):
    words = list(args)
    try:
        on = models.parse_date(words[0]) if words else models.today()
    except ValueError as err:
        print(str(err), file=out)
        return 1
    late = models.overdue(on)
    if not late:
        print("nothing is overdue", file=out)
        return 0
    for loan, days_late in late:
        print("book %d  member %d  due %s  %d days late"
              % (loan.book_id, loan.member_id, loan.due, days_late), file=out)


def renew_command(args, out):
    words = list(args)
    try:
        book_id = int(words[0])
    except (IndexError, ValueError):
        print("not renewed: BOOK_ID must be a number", file=out)
        return 1
    try:
        loan = models.renew(book_id)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("due %s" % loan.due, file=out)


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
    "books": (books_command, "list the books: books [--sort title|author] [--available] [--tag TAG]"),
    "tags": (tags_command, "list tags and their book counts"),
    "damaged": (damaged_command, "list damaged books"),
    "repair": (repair_command, "repair a book: repair ID"),
    "search": (search_command, "find the books whose title or author has WORDS: search WORDS..."),
    "authors": (authors_command, "list the authors and their number of books"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "history": (history_command, "list a member's loan history: history MEMBER_ID"),
    "stats": (stats_command, "show library loan statistics"),
    "rate": (rate_command, "rate a book: rate BOOK_ID STARS"),
    "top": (top_command, "list the best rated books"),
    "tags": (tags_command, "list the tags in use and how many books have each"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]..."),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "remove-book": (remove_book_command, "remove a book that is in: remove-book ID"),
    "rename-book": (rename_book_command, "change the title of a book: rename-book ID TITLE..."),
    "add-member": (add_member_command, "add a member: add-member NAME [--email ADDRESS]"),
    "reference": (reference_command, "keep a book in the library: reference ID"),
    "unreference": (unreference_command, "make a book lendable: unreference ID"),
    "references": (references_command, "list the reference books"),
    "email": (email_command, "set a member email: email MEMBER_ID ADDRESS"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE]"),
    "renew": (renew_command, "renew a loan, due LOAN_DAYS later: renew BOOK_ID"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a suspended member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "fines": (fines_command, "list the members who owe money, the most first"),
    "pay": (pay_command, "pay part of a member's fines: pay MEMBER_ID AMOUNT"),
    "holds": (holds_command, "list the holds on a book: holds BOOK_ID"),
    "hold": (hold_command, "hold a book for a member: hold BOOK_ID MEMBER_ID"),
    "log": (log_command, "show the log, newest first: log [books|members|loans]"),
    "clear-log": (clear_log_command, "empty the log"),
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
