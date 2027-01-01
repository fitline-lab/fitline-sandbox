"""The command line: python3 -m shelf.cli <command>."""

import sys
from datetime import date

from shelf import models, routes


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        if book.reference:
            line += " (reference)"
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
        rating, _ = models.book_rating(book.id)
        if rating is not None:
            line += " *%.1f" % rating
        if models.is_out(book.id):
            line += " (out)"
        print(line, file=out)


USAGE_BOOKS = "usage: books [--sort title|author] [--tag WORD] [--available]"


def book_options(args):
    """Read --sort VALUE (or --sort=VALUE), --available and --tag WORD.
    Return (sort, available, tag).

    Raise UsageError for an unknown option or a missing --tag word, and
    ValueError for a bad sort.
    """
    sort, available, tag = None, None, None
    args = list(args)
    while args:
        word = args.pop(0)
        if word == "--available":
            available = True
        elif word == "--sort":
            if not args:
                raise ValueError("sort must be title or author")
            sort = args.pop(0)
        elif word.startswith("--sort="):
            sort = word[len("--sort="):]
        elif word == "--tag" and args:
            tag = args.pop(0)
        else:
            raise UsageError(USAGE_BOOKS)
    return models.check_sort(sort), available, tag


class UsageError(ValueError):
    """A command line that does not fit its command. The exit code is 2."""


def books_command(args, out):
    try:
        sort, available, tag = book_options(args)
    except UsageError as err:
        print(err, file=out)
        return 2
    except ValueError as err:
        print(err, file=out)
        return 1
    books = models.select_books("", sort, available)
    if tag is not None:
        tagged = {b.id for b in models.books_with_tag(tag)}
        books = [b for b in books if b.id in tagged]
    print_books(books, out)


def references_command(args, out):
    references = list(models.REFERENCE_BOOKS)
    if references:
        print_books(references, out)
    else:
        print("no reference books", file=out)
def search_command(args, out):
    books = models.select_books(" ".join(args))
    if not books:
        print("no books found", file=out)
        return 0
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
        if member.owes > 0:
            line += " owes %d" % member.owes
        print(line, file=out)


def fines_command(args, out):
    owing = models.fines_owed()
    if not owing:
        print("no fines", file=out)
        return 0
    for member in owing:
        print("%d  %s  %d" % (member.id, member.name, member.owes), file=out)


def pay_command(args, out):
    body = {
        "member_id": number_or_text(args[0]) if len(args) > 0 else None,
        "amount": number_or_text(args[1]) if len(args) > 1 else None,
    }
    status, data = routes.create_payment(body, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("member %d owes %d" % (data["id"], data["owes"]), file=out)


def set_suspended_command(args, out, suspended):
    """Suspend or unsuspend the member whose id is the first argument."""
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
        if args[i] == "--tag":
            # A missing word becomes an empty tag, which is refused.
            tags.append(args[i + 1] if i + 1 < len(args) else "")
            i += 2
        elif args[i] == "--isbn":
            isbn = args[i + 1] if i + 1 < len(args) else None
            i += 2
        else:
            words.append(args[i])
            i += 1
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn=isbn, tags=tags)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def isbn_command(args, out):
    isbn = args[0] if args else None
    try:
        isbn = models.normalize_isbn(isbn)
    except ValueError:
        isbn = None
    book = models.find_isbn(isbn) if isbn is not None else None
    if book is None:
        print("no such book", file=out)
        return 1
    print_books([book], out)


def parse_id(text):
    """A number from the command line, or None when it is not one."""
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


def holds_command(args, out):
    """List the holds of the book whose id is the first argument."""
    book_id = parse_id(args[0]) if args else None
    if book_id is None or models.find_book(book_id) is None:
        print("no such book", file=out)
        return 1
    queue = models.holds_on(book_id)
    if not queue:
        print("no holds", file=out)
        return 0
    for hold in queue:
        print("%d  member %d" % (models.position(hold), hold.member_id), file=out)


def as_id(text):
    """The number of an id argument. Text that is not a number stays as it is."""
    number = parse_id(text)
    return text if number is None else number


def hold_command(args, out):
    """Put the member (second argument) on hold for the book (first argument)."""
    body = {
        "book_id": as_id(args[0]) if len(args) > 0 else None,
        "member_id": as_id(args[1]) if len(args) > 1 else None,
    }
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
        email = args[option + 1] if option + 1 < len(args) else ""
        del args[option:option + 2]
    try:
        member = models.add_member(" ".join(args), email)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


def overdue_command(args, out):
    try:
        on = models.parse_date(args[0]) if args else date.today()
    except ValueError as err:
        print(str(err), file=out)
        return 1
    late = models.overdue(on)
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
    try:
        loan = models.renew(book_id)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("due %s" % loan.due, file=out)


def reference_command(args, out):
    return change_reference_command(args, out, True)


def unreference_command(args, out):
    return change_reference_command(args, out, False)


def change_reference_command(args, out, reference):
    from shelf import routes

    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        book_id = None
    status, answer = routes.set_book_reference(
        {"id": book_id, "reference": reference}, {}
    )
    if status != 200:
        print(answer["error"], file=out)
        return 1
    if reference:
        print("book %d stays in the library" % book_id, file=out)
    else:
        print("book %d can be lent" % book_id, file=out)
def email_command(args, out):
    try:
        member_id = int(args[0])
    except (IndexError, ValueError):
        print("no such member", file=out)
        return 1
    member = models.find_member(member_id)
    if member is None:
        print("no such member", file=out)
        return 1
    try:
        models.set_member_email(member, args[1])
    except (IndexError, ValueError) as err:
        print(str(err) if isinstance(err, ValueError) else "that is not an email address", file=out)
        return 1
    print("member %d has email %s" % (member.id, member.email), file=out)
def number_or_text(word):
    """The word as a whole number when it is one, else the word itself."""
    try:
        return int(word)
    except ValueError:
        return word


def rate_command(args, out):
    if len(args) != 2:
        print("usage: rate BOOK_ID STARS", file=out)
        return 2
    body = {"id": number_or_text(args[0]), "stars": number_or_text(args[1])}
    status, data = routes.rate_book(body, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("book %d rated %.1f" % (data["id"], data["rating"]), file=out)


def log_command(args, out):
    kind = args[0] if args else None
    if kind is not None and kind not in models.LOG_KINDS:
        print("kind must be books, members or loans", file=out)
        return 1
    entries = models.log_entries(kind)
    if not entries:
        print("the log is empty", file=out)
        return 0
    for entry in entries:
        print("%d  %s" % (entry.number, entry.what), file=out)


def clear_log_command(args, out):
    print("cleared %d entries" % models.clear_log(), file=out)


def remove_book_command(args, out):
    if not args:
        print("no such book", file=out)
        return 1
    status, data = routes.remove_book({"id": number_or_text(args[0])}, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("removed book %d" % data["id"], file=out)


def rename_book_command(args, out):
    if not args:
        print("no such book", file=out)
        return 1
    body = {"id": number_or_text(args[0]), "title": " ".join(args[1:])}
    status, data = routes.update_book(body, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("renamed book %d" % data["id"], file=out)


def history_command(args, out):
    """List the loans of the member whose id is the first argument, latest first."""
    member_id = parse_id(args[0]) if args else None
    if member_id is None or models.find_member(member_id) is None:
        print("no such member", file=out)
        return 1
    for entry in models.history(member_id=member_id):
        if entry.returned is None:
            end = "still out"
        else:
            end = "returned %s" % entry.returned
        print("%s  book %d  %s" % (entry.lent, entry.book_id, end), file=out)
    return 0


def stats_command(args, out):
    _, data = routes.show_stats(None, {})
    print("books %d  members %d  loans %d  returns %d"
          % (data["books"], data["members"], data["loans"], data["returns"]), file=out)


def top_command(args, out):
    books = routes.best_rated_books()
    if not books:
        print("no rated books", file=out)
        return 0
    print_books(books, out)


# The command table: name -> (function, help).
COMMANDS = {
    "references": (references_command, "list the reference books"),
    "books": (
        books_command,
        "list the books: books [--sort title|author] [--tag WORD] [--available]",
    ),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and their number of books"),
    "rate": (rate_command, "rate a book: rate BOOK_ID STARS"),
    "top": (top_command, "list the best rated books"),
    "history": (
        history_command,
        "list a member's loans, latest first: history MEMBER_ID",
    ),
    "stats": (
        stats_command,
        "show the numbers of books, members, loans and returns: stats",
    ),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "tags": (tags_command, "list the tags and how many books have each"),
    "add-book": (
        add_book_command,
        "add a book: add-book TITLE AUTHOR [--tag WORD ...] [--isbn NUMBER]",
    ),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE]"),
    "renew": (renew_command, "renew a loan, due 14 days later: renew BOOK_ID"),
    "reference": (reference_command, "make a book reference-only: reference ID"),
    "unreference": (unreference_command, "make a book lendable: unreference ID"),
    "email": (email_command, "set a member email: email MEMBER_ID ADDRESS"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a suspended member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "holds": (holds_command, "list the holds of a book, the next first: holds BOOK_ID"),
    "hold": (hold_command, "put a member on hold for a book: hold BOOK_ID MEMBER_ID"),
    "log": (log_command, "show the log, newest first: log [books|members|loans]"),
    "clear-log": (clear_log_command, "empty the log"),
    "remove-book": (remove_book_command, "remove a book from the shelf: remove-book ID"),
    "rename-book": (
        rename_book_command,
        "change the title of a book: rename-book ID TITLE...",
    ),
    "fines": (fines_command, "list the members who owe fines, the most first"),
    "pay": (pay_command, "pay a fine: pay MEMBER_ID AMOUNT (in cents)"),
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
