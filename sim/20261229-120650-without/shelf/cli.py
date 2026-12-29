"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models, routes


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        if book.reference:
            line += " (reference)"
        if book.damage is not None:
            line += " (damaged)"
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
        if models.is_out(book.id):
            line += " (out)"
        rating, _ = models.rating_of(book.id)
        if rating is not None:
            line += " *%.1f" % rating
        print(line, file=out)


def books_command(args, out):
    sort, available, tag = None, None, None
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--sort":
            sort = args[i + 1] if i + 1 < len(args) else ""
            i += 1
        elif arg.startswith("--sort="):
            sort = arg.split("=", 1)[1]
        elif arg == "--available":
            available = "yes"
        elif arg == "--tag":
            if i + 1 >= len(args):
                print("usage: books [--tag WORD]", file=out)
                return 2
            tag = args[i + 1].strip().lower()
            i += 1
        else:
            print("unknown option: %s" % arg, file=out)
            return 2
        i += 1
    try:
        books = models.search_books(None, sort, available)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    if tag is not None:
        books = [b for b in books if tag in b.tags]
    print_books(books, out)


def rate_command(args, out):
    words = list(args) + ["", ""]
    try:
        book_id = int(words[0])
    except ValueError:
        book_id = None
    try:
        stars = int(words[1])
    except ValueError:
        stars = None
    try:
        book = models.rate_book(book_id, stars)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    rating, _ = models.rating_of(book.id)
    print("book %d rated %.1f" % (book.id, rating), file=out)


def top_command(args, out):
    books = models.top_books()
    if not books:
        print("no rated books", file=out)
        return
    print_books(books, out)


def damaged_command(args, out):
    damaged = [book for book in models.BOOKS if book.damage is not None]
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
    models.repair(book)
    print("repaired book %d" % book.id, file=out)


def search_command(args, out):
    books = models.search_books(" ".join(args))
    if not books:
        print("no books found", file=out)
        return
    print_books(books, out)


def authors_command(args, out):
    for author, count in models.authors():
        print("%s  %d" % (author, count), file=out)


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
        print(line, file=out)


def change_suspension(args, out, suspended):
    """Suspend or unsuspend the member whose id is args[0]."""
    if not args:
        print("not changed: id is needed", file=out)
        return 1
    try:
        member = models.set_suspended(int(args[0]), suspended)
    except ValueError:
        member = None
    if member is None:
        print("no such member", file=out)
        return 1
    if suspended:
        print("member %d suspended" % member.id, file=out)
    else:
        print("member %d can borrow again" % member.id, file=out)


def suspend_command(args, out):
    return change_suspension(args, out, True)


def unsuspend_command(args, out):
    return change_suspension(args, out, False)


def suspended_command(args, out):
    for member in models.MEMBERS:
        if member.suspended:
            print("%d  %s" % (member.id, member.name), file=out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def add_book_command(args, out):
    words, tags = [], []
    isbn = None
    args = list(args)
    i = 0
    while i < len(args):
        if args[i] in ("--tag", "--isbn"):
            # A missing value counts as empty, which is refused.
            value = args[i + 1] if i + 1 < len(args) else ""
            if args[i] == "--tag":
                tags.append(value)
            else:
                isbn = value
            i += 2
        else:
            words.append(args[i])
            i += 1
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn, tags=tags)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def _book_id(args):
    """The book id in args[0], or None when it is missing or not a number."""
    return int(args[0]) if args and args[0].isdigit() else None


def remove_book_command(args, out):
    book = models.find_book(_book_id(args))
    if book is None:
        print("no such book", file=out)
        return 1
    if models.is_out(book.id):
        print("the book is out", file=out)
        return 1
    models.remove_book(book)
    print("removed book %d" % book.id, file=out)


def rename_book_command(args, out):
    book = models.find_book(_book_id(args))
    if book is None:
        print("no such book", file=out)
        return 1
    try:
        models.update_book(book, {"title": " ".join(args[1:])})
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("renamed book %d" % book.id, file=out)


def isbn_command(args, out):
    book = models.find_book_by_isbn(args[0] if args else "")
    if book is None:
        print("no such book", file=out)
        return 1
    print_books([book], out)


def holds_command(args, out):
    try:
        book = models.find_book(int(args[0]))
    except (IndexError, ValueError):
        book = None
    if book is None:
        print("no such book", file=out)
        return 1
    queue = models.holds_of_book(book.id)
    if not queue:
        print("no holds", file=out)
    for position, hold in enumerate(queue, 1):
        print("%d  member %d" % (position, hold.member_id), file=out)


def hold_command(args, out):
    try:
        book_id, member_id = int(args[0]), int(args[1])
    except (IndexError, ValueError):
        book_id = member_id = None
    status, data = routes.create_hold({"book_id": book_id, "member_id": member_id}, {})
    if status != 201:
        print(data["error"], file=out)
        return 1
    print("hold %d" % data["position"], file=out)


def add_member_command(args, out):
    args = list(args)
    email = None
    if "--email" in args:
        position = args.index("--email")
        email = args[position + 1] if position + 1 < len(args) else None
        del args[position:position + 2]
    try:
        member = models.add_member(" ".join(args), email)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


def reference_command(args, out):
    from shelf import routes
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        book_id = None
    status, data = routes.set_book_reference({"id": book_id}, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("book %d stays in the library" % book_id, file=out)


def unreference_command(args, out):
    from shelf import routes
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        book_id = None
    status, data = routes.set_book_reference(
        {"id": book_id, "reference": False}, {}
    )
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("book %d can be lent" % book_id, file=out)


def references_command(args, out):
    print_books(models.REFERENCE_BOOKS, out)
    if not models.REFERENCE_BOOKS:
        print("no reference books", file=out)

def log_command(args, out):
    kind = args[0] if args else None
    try:
        entries = models.log_entries(kind)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    if not entries:
        print("the log is empty", file=out)
    for entry in entries:
        print("%d  %s" % (entry.number, entry.what), file=out)


def clear_log_command(args, out):
    print("cleared %d entries" % models.clear_log(), file=out)


def overdue_command(args, out):
    on = args[0] if args else models.today_text()
    try:
        models.parse_day(on)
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


def history_command(args, out):
    member_id = int(args[0]) if args and args[0].isdigit() else None
    member = models.find_member(member_id)
    if member is None:
        print("no such member", file=out)
        return 1
    for loan in models.history(member_id=member.id):
        if loan.returned is None:
            end = "still out"
        else:
            end = "returned %s" % loan.returned
        print("%s  book %d  %s" % (loan.lent, loan.book_id, end), file=out)


def stats_command(args, out):
    print("books %d  members %d  loans %d  returns %d"
          % (len(models.BOOKS), len(models.MEMBERS), len(models.LOANS),
             models.returns_count()), file=out)


def renew_command(args, out):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        print("renew needs a book id: renew BOOK_ID", file=out)
        return 1
    try:
        loan = models.renew(book_id)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("due %s" % loan.due, file=out)

def email_command(args, out):
    member_id = int(args[0]) if args and args[0].isdigit() else None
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
        "list the books: books [--sort title|author] [--available] [--tag WORD]",
    ),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and how many books each has"),
    "tags": (tags_command, "list the tags with how many books have each"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "add-book": (
        add_book_command,
        "add a book: add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]",
    ),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "remove-book": (remove_book_command, "remove a book: remove-book ID"),
    "rename-book": (rename_book_command, "change a book's title: rename-book ID TITLE..."),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "reference": (reference_command, "keep a book in the library: reference ID"),
    "unreference": (unreference_command, "make a book lendable: unreference ID"),
    "references": (references_command, "list the reference books"),
    "rate": (rate_command, "rate a book from 1 to 5 stars: rate BOOK_ID STARS"),
    "top": (top_command, "list the best rated books"),
    "overdue": (overdue_command, "list the loans overdue on DATE (default today): overdue [DATE]"),
    "renew": (renew_command, "renew a loan, moving its due day later: renew BOOK_ID"),
    "damaged": (damaged_command, "list damaged books"),
    "repair": (repair_command, "repair a book: repair ID"),
    "email": (email_command, "set a member email: email MEMBER_ID ADDRESS"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a suspended member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "log": (log_command, "show the log, newest first: log [books|members|loans]"),
    "clear-log": (clear_log_command, "empty the log"),
    "holds": (holds_command, "list the holds on a book: holds BOOK_ID"),
    "hold": (hold_command, "put a member on hold for a book: hold BOOK_ID MEMBER_ID"),
    "history": (history_command, "list a member's loans, latest first: history MEMBER_ID"),
    "stats": (stats_command, "count the books, members, loans and returns: stats"),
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
