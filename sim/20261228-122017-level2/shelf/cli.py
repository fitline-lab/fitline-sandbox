"""The command line: python3 -m shelf.cli <command>."""

import io
import sys

from shelf import config, models, routes


SORTS = ("title", "author")


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        if models.is_out(book.id):
            line += " (out)"
        rating = models.book_rating(book)
        if rating is not None:
            line += " *%.1f" % rating
        print(line, file=out)


_print_books_without_reference = print_books


def print_books(books, out):
    """Print book lines, adding the reference marker after other markers."""
    books = list(books)
    buffer = io.StringIO()
    _print_books_without_reference(books, buffer)
    for book, line in zip(books, buffer.getvalue().splitlines()):
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
        if book.reference:
            line += " (reference)"
        print(line, file=out)


def books_command(args, out):
    tags = []
    args = list(args)
    while "--tag" in args:
        i = args.index("--tag")
        tags.append(args[i + 1] if i + 1 < len(args) else "")
        del args[i:i + 2]
    sort, available = None, None
    while args:
        option = args.pop(0)
        if option.startswith("--sort="):
            sort = option[len("--sort="):]
        elif option == "--sort":
            sort = args.pop(0) if args else ""
        elif option == "--available":
            available = True
            continue
        else:
            print("unknown option: %s" % option, file=out)
            return 1
        if sort not in SORTS:
            print("sort must be title or author", file=out)
            return 1
    books = models.search_books(models.BOOKS, None, sort, available)
    for tag in tags:
        books = models.books_with_tag(tag, books)
    print_books(books, out)


def search_command(args, out):
    books = models.search_books(models.BOOKS, " ".join(args))
    if not books:
        print("no books found", file=out)
    print_books(books, out)


def authors_command(args, out):
    for author, count in models.authors():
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


def set_suspended_command(args, out, suspended):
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
    return set_suspended_command(args, out, True)


def unsuspend_command(args, out):
    return set_suspended_command(args, out, False)


def suspended_command(args, out):
    for member in sorted(models.MEMBERS, key=lambda m: m.id):
        if member.suspended:
            print("%d  %s" % (member.id, member.name), file=out)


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
    print("cleared %d entries" % models.clear_log(), file=out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def rate_command(args, out):
    if len(args) != 2:
        print("usage: rate BOOK_ID STARS", file=out)
        return 1
    book_id, stars = args
    try:
        book_id = int(book_id)
    except ValueError:
        pass  # no such book: the model says so below
    try:
        stars = int(stars)
    except ValueError:
        pass  # not a number: the model says so below
    try:
        models.rate_book(book_id, stars)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    book = models.find_book(book_id)
    print("book %d rated %.1f" % (book.id, models.book_rating(book)), file=out)


def top_command(args, out):
    best = models.top_books()
    if not best:
        print("no rated books", file=out)
        return 0
    print_books(best, out)


def add_book_command(args, out):
    words = list(args)
    tags = []
    while "--tag" in words:
        index = words.index("--tag")
        if index + 1 >= len(words):
            print("not added: tags must be a list of words", file=out)
            return 1
        tags.append(words[index + 1])
        del words[index:index + 2]
    isbn = None
    if "--isbn" in words:
        index = words.index("--isbn")
        isbn = words[index + 1] if index + 1 < len(words) else ""
        words = words[:index]
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn, tags)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def isbn_command(args, out):
    book = models.find_book_by_isbn(args[0] if args else "")
    if book is None:
        print("no such book", file=out)
        return 1
    print_books([book], out)


def int_arg(args, index):
    """The argument at index as a number, or None when it is missing or not one."""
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
    for position, hold in enumerate(queue, 1):
        print("%d  member %d" % (position, hold.member_id), file=out)


def hold_command(args, out):
    body = {"book_id": int_arg(args, 0), "member_id": int_arg(args, 1)}
    status, data = routes.create_hold(body, {})
    if status != 201:
        print(data["error"], file=out)
        return 1
    print("hold %d" % data["position"], file=out)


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


def references_command(args, out):
    references = [book for book in models.BOOKS if book.reference]
    if references:
        print_books(references, out)
    else:
        print("no reference books", file=out)


def reference_command(args, out):
    return change_reference_command(args, out, True)


def unreference_command(args, out):
    return change_reference_command(args, out, False)


def change_reference_command(args, out, reference):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        print("id is needed", file=out)
        return 1
    book = models.find_book(book_id)
    if book is None:
        print("no such book", file=out)
        return 1
    try:
        models.set_reference(book, reference)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    if reference:
        print("book %d stays in the library" % book.id, file=out)
    else:
        print("book %d can be lent" % book.id, file=out)
def email_command(args, out):
    member_id = int(args[0]) if args and args[0].isdigit() else None
    member = models.find_member(member_id)
    if member is None:
        print("no such member", file=out)
        return 1
    try:
        member.email = models.check_email(args[1] if len(args) > 1 else None, member)
    except (ValueError, IndexError) as err:
        print(str(err), file=out)
        return 1
    print("member %d has email %s" % (member.id, member.email), file=out)



def overdue_command(args, out):
    try:
        day = models.parse_date(args[0] if args else models.today())
    except ValueError as err:
        print(str(err), file=out)
        return 1
    late = models.overdue(day)
    if not late:
        print("nothing is overdue", file=out)
    for loan, days in late:
        print("book %d  member %d  due %s  %d days late"
              % (loan.book_id, loan.member_id, loan.due, days), file=out)


def history_command(args, out):
    try:
        member_id = int(args[0])
    except (IndexError, ValueError):
        member_id = None
    if models.find_member(member_id) is None:
        print("no such member", file=out)
        return 1
    for loan in models.history(member_id=member_id):
        state = ("returned %s" % loan.returned) if loan.returned else "still out"
        print("%s  book %d  %s" % (loan.lent, loan.book_id, state), file=out)


def stats_command(args, out):
    print("books %d  members %d  loans %d  returns %d"
          % (len(models.BOOKS), len(models.MEMBERS), len(models.LOANS),
             models.returns_count()), file=out)


def fines_command(args, out):
    owing = models.debtors()
    if not owing:
        print("no fines", file=out)
    for member in owing:
        print("%d  %s  %d" % (member.id, member.name, member.owes), file=out)


def pay_command(args, out):
    member_id, amount = (list(args) + ["", ""])[:2]
    try:
        member_id = int(member_id)
    except ValueError:
        pass  # no such member: the model says so below
    try:
        amount = int(amount)
    except ValueError:
        pass  # not a whole number: the model says so below
    try:
        member = models.pay(member_id, amount)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("member %d owes %d" % (member.id, member.owes), file=out)


def renew_command(args, out):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        print("the book is not out", file=out)
        return 1
    try:
        loan = models.renew(book_id)
    except LookupError as err:
        print("the book is not out", file=out)
        return 1
    except ValueError as err:
        print("no renewals left", file=out)
        return 1
    print("due %s" % loan.due, file=out)


def remove_book_command(args, out):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        print("no such book", file=out)
        return 1
    try:
        models.remove_book(book_id)
    except LookupError:
        print("no such book", file=out)
        return 1
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("removed book %d" % book_id, file=out)


def rename_book_command(args, out):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        print("no such book", file=out)
        return 1
    try:
        models.update_book(book_id, {"title": " ".join(args[1:])})
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("renamed book %d" % book_id, file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books: books [--tag WORD] [--sort title|author] [--available]"),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and their number of books"),
    "tags": (lambda args, out: ([(print("%s  %d" % x, file=out)) for x in models.tag_counts()] and 0), "list tags"),
    "members": (members_command, "list the members"),
    "rate": (rate_command, "rate a book from 1 to %d stars: rate BOOK_ID STARS" % config.MAX_STARS),
    "top": (top_command, "list the best rated books"),
    "remove-book": (remove_book_command, "remove a book that is not out: remove-book ID"),
    "rename-book": (rename_book_command, "change the title of a book: rename-book ID TITLE..."),
    "loans": (loans_command, "list the books that are out"),
    "log": (log_command, "list the log, newest first: log [books|members|loans]"),
    "clear-log": (clear_log_command, "empty the log"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--tag WORD]... [--isbn NUMBER]"),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME [--email ADDRESS]"),
    "email": (email_command, "set a member email: email MEMBER_ID ADDRESS"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE], DATE is YYYY-MM-DD, default today"),
    "renew": (renew_command, "renew a loan: renew BOOK_ID"),
    "history": (history_command, "list the loans a member made, latest first: history MEMBER_ID"),
    "stats": (stats_command, "print the numbers of books, members, loans and returns"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "fines": (fines_command, "list the members who owe fines, the most first"),
    "pay": (pay_command, "pay part of a member's fines: pay MEMBER_ID AMOUNT, AMOUNT in cents"),
    "holds": (holds_command, "list the holds on a book: holds BOOK_ID"),
    "hold": (hold_command, "put a member in the queue for a book: hold BOOK_ID MEMBER_ID"),
}

COMMANDS.update({
    "references": (references_command, "list the reference books"),
    "reference": (reference_command, "make a book stay in the library: reference ID"),
    "unreference": (unreference_command, "make a book lendable: unreference ID"),
})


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
