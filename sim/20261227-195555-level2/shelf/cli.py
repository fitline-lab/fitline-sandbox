"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models, routes


def split_options(args):
    """Split the arguments into (the plain words, the --tag values, the --isbn value).

    A --tag or --isbn with no value gives "" (a value that is then refused).
    The --isbn value is None when there is no --isbn.
    """
    words, tags, isbn = [], [], None
    args = list(args)
    i = 0
    while i < len(args):
        if args[i] == "--tag":
            tags.append(args[i + 1] if i + 1 < len(args) else "")
            i += 2
        elif args[i] == "--isbn":
            isbn = args[i + 1] if i + 1 < len(args) else ""
            i += 2
        else:
            words.append(args[i])
            i += 1
    return words, tags, isbn


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        rating, _ = models.rating_of(book.id)
        if rating is not None:
            line += " *%.1f" % rating
        if models.is_out(book.id):
            line += " (out)"
        if book.reference:
            line += " (reference)"
        # The tags come last, so the line ends with them.
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
        print(line, file=out)


def books_command(args, out):
    sort, available, tags = None, None, []
    index = 0
    while index < len(args):
        arg = args[index]
        if arg == "--sort" or arg.startswith("--sort="):
            if arg == "--sort":
                index += 1
                sort = args[index] if index < len(args) else ""
            else:
                sort = arg[len("--sort="):]
            if sort not in ("title", "author"):
                print("sort must be title or author", file=out)
                return 1
        elif arg == "--available":
            available = True
        elif arg == "--tag":
            index += 1
            tags.append(args[index] if index < len(args) else "")
        else:
            print("unknown option: %s" % arg, file=out)
            return 1
        index += 1
    try:
        wanted = models.clean_tags(tags)
    except ValueError as err:
        print("not listed: %s" % err, file=out)
        return 1
    books = models.find_books(sort=sort, available=available)
    if wanted:
        books = [b for b in books if all(t in b.tags for t in wanted)]
    print_books(books, out)


def _as_number(text):
    """The number that text spells, or the text itself when it is not one."""
    try:
        return int(text)
    except ValueError:
        return text


def rate_command(args, out):
    book_id, stars = (list(args) + ["", ""])[:2]
    status, data = routes.rate_book({"id": _as_number(book_id), "stars": _as_number(stars)}, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("book %d rated %.1f" % (data["id"], data["rating"]), file=out)


def top_command(args, out):
    books = models.top_rated()
    if not books:
        print("no rated books", file=out)
        return
    print_books(books, out)


def search_command(args, out):
    books = models.find_books(text=" ".join(args))
    if not books:
        print("no books found", file=out)
        return
    print_books(books, out)


def authors_command(args, out):
    for name, count in models.authors():
        print("%s  %d" % (name, count), file=out)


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


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def references_command(args, out):
    books = [book for book in models.BOOKS if book.reference]
    if not books:
        print("no reference books", file=out)
    else:
        print_books(books, out)


def change_reference_command(args, out, reference):
    value = args[0] if args else None
    try:
        book_id = int(value) if value is not None else None
    except ValueError:
        book_id = None
    try:
        book = models.set_reference(book_id, reference)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("book %d %s" % (book.id, "stays in the library" if reference else "can be lent"),
          file=out)


def _change_suspension(args, out, suspended):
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
    return _change_suspension(args, out, True)


def unsuspend_command(args, out):
    return _change_suspension(args, out, False)


def suspended_command(args, out):
    for member in sorted(models.MEMBERS, key=lambda m: m.id):
        if member.suspended:
            print("%d  %s" % (member.id, member.name), file=out)


def add_book_command(args, out):
    words, tags, isbn = split_options(args)
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn, tags)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def _book_id(args):
    try:
        return int(args[0])
    except (IndexError, ValueError):
        return None


def remove_book_command(args, out):
    try:
        book = models.remove_book(_book_id(args))
    except LookupError:
        print("no such book", file=out)
        return 1
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("removed book %d" % book.id, file=out)


def rename_book_command(args, out):
    try:
        book = models.update_book(_book_id(args), {"title": " ".join(args[1:])})
    except LookupError:
        print("no such book", file=out)
        return 1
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


def log_command(args, out):
    kind = args[0] if args else None
    if len(args) > 1 or (kind is not None and kind not in ("books", "members", "loans")):
        print("kind must be books, members or loans", file=out)
        return 1
    entries = models.LOGS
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
        for entry in reversed(entries):
            print("%d  %s" % (entry.number, entry.what), file=out)


def clear_log_command(args, out):
    count = len(models.LOGS)
    models.LOGS.clear()
    print("cleared %d entries" % count, file=out)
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


def holds_command(args, out):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        book_id = None
    if models.find_book(book_id) is None:
        print("no such book", file=out)
        return 1
    waiting = models.holds_for(book_id)
    if not waiting:
        print("no holds", file=out)
        return 0
    for position, hold in enumerate(waiting, start=1):
        print("%d  member %d" % (position, hold.member_id), file=out)


def hold_command(args, out):
    # The same checks and messages as POST /holds.
    body = {}
    for key, value in zip(("book_id", "member_id"), args[:2]):
        try:
            body[key] = int(value)
        except ValueError:
            body[key] = None
    status, data = routes.create_hold(body, {})
    if status != 201:
        print(data["error"], file=out)
        return 1
    print("hold %d" % data["position"], file=out)


def history_command(args, out):
    try:
        member_id = int(args[0])
    except (IndexError, ValueError):
        member_id = None
    if models.find_member(member_id) is None:
        print("no such member", file=out)
        return 1
    entries = models.history(member_id=member_id)
    if not entries:
        print("no loans", file=out)
        return 0
    for entry in entries:
        state = "still out" if entry.returned is None else "returned %s" % entry.returned
        print("%s  book %d  %s" % (entry.lent, entry.book_id, state), file=out)


def stats_command(args, out):
    _, data = routes.show_stats(None, {})
    print("books %d  members %d  loans %d  returns %d"
          % (data["books"], data["members"], data["loans"], data["returns"]), file=out)


def fines_command(args, out):
    owing = models.debtors()
    if not owing:
        print("no fines", file=out)
        return 0
    for member in owing:
        print("%d  %s  %d" % (member.id, member.name, member.owes), file=out)


def pay_command(args, out):
    # The same checks and messages as POST /payments.
    body = {}
    for key, value in zip(("member_id", "amount"), args[:2]):
        try:
            body[key] = int(value)
        except ValueError:
            body[key] = None
    status, data = routes.create_payment(body, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("member %d owes %d" % (data["id"], data["owes"]), file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "history": (history_command, "list a member's loans, latest first: history MEMBER_ID"),
    "stats": (stats_command, "show the counts of books, members, loans and returns"),
    "books": (
        books_command,
        "list the books: books [--sort title|author] [--available] [--tag WORD]",
    ),
    "rate": (rate_command, "rate a book: rate BOOK_ID STARS"),
    "top": (top_command, "list the best rated books"),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and how many books each has"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "tags": (tags_command, "list the tags and how many books have each"),
    "references": (references_command, "list the reference books"),
    "reference": (lambda args, out: change_reference_command(args, out, True),
                  "make a book reference-only: reference ID"),
    "unreference": (lambda args, out: change_reference_command(args, out, False),
                    "make a reference book lendable: unreference ID"),
    "add-book": (
        add_book_command,
        "add a book: add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]",
    ),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "remove-book": (remove_book_command, "remove a book: remove-book ID"),
    "rename-book": (rename_book_command, "change a book's title: rename-book ID TITLE..."),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE]"),
    "renew": (renew_command, "renew a loan for LOAN_DAYS more: renew BOOK_ID"),
    "log": (log_command, "show the log: log [KIND]"),
    "clear-log": (clear_log_command, "clear the log"),
    "email": (email_command, "set a member email: email MEMBER_ID ADDRESS"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "holds": (holds_command, "list the holds on a book: holds BOOK_ID"),
    "hold": (hold_command, "put a member on hold for a book: hold BOOK_ID MEMBER_ID"),
    "fines": (fines_command, "list the members who owe money, the most first"),
    "pay": (pay_command, "pay part of a member's fines: pay MEMBER_ID AMOUNT"),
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
