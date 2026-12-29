"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models, routes


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        rating = models.book_rating(book.id)
        if rating is not None:
            line += " *%.1f" % rating
        if book.damage is not None:
            line += " (damaged)"
        if models.is_out(book.id):
            line += " (out)"
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
        print(line, file=out)


def books_command(args, out):
    sort, available, tag = None, None, None
    args = list(args)
    i = 0
    while i < len(args):
        if args[i] == "--sort":
            sort = args[i + 1] if i + 1 < len(args) else ""
            i += 2
        elif args[i] == "--available":
            available = "yes"
            i += 1
        elif args[i] == "--tag" and i + 1 < len(args):
            tag = args[i + 1]
            i += 2
        else:
            print("unknown option: %s" % args[i], file=out)
            return 1
    try:
        books = models.search_books(sort=sort, available=available, tag=tag)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print_books(books, out)


def tags_command(args, out):
    for tag, n in models.tag_counts():
        print("%s  %d" % (tag, n), file=out)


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


def remove_book_command(args, out):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        print("no such book", file=out)
        return 1
    book = models.find_book(book_id)
    if book is None:
        print("no such book", file=out)
        return 1
    if models.is_out(book.id):
        print("the book is out", file=out)
        return 1
    models.remove_book(book.id)
    print("removed book %d" % book.id, file=out)


def rename_book_command(args, out):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        print("no such book", file=out)
        return 1
    book = models.find_book(book_id)
    if book is None:
        print("no such book", file=out)
        return 1
    try:
        models.update_book(book, {"title": " ".join(args[1:])})
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("renamed book %d" % book.id, file=out)


def search_command(args, out):
    books = models.search_books(text=" ".join(args))
    if not books:
        print("no books found", file=out)
    print_books(books, out)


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


def change_suspension(args, out, suspended):
    """Suspend or unsuspend the member named by args[0]. Return the exit code."""
    try:
        member = models.set_suspended(int(args[0]), suspended)
    except (IndexError, ValueError):
        member = None
    if member is None:
        print("no such member", file=out)
        return 1
    if suspended:
        print("member %d suspended" % member.id, file=out)
    else:
        print("member %d can borrow again" % member.id, file=out)
    return 0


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

def history_command(args, out):
    try:
        member_id = int(args[0])
        if models.find_member(member_id) is None: raise ValueError
    except (IndexError, ValueError):
        print("no such member", file=out); return 1
    for loan in reversed([l for l in models.HISTORY if l.member_id == member_id]):
        print("%s  book %d  %s" % (loan.lent, loan.book_id, "returned %s" % loan.returned if loan.returned else "still out"), file=out)

def stats_command(args, out):
    print("books %d  members %d  loans %d  returns %d" % (len(models.BOOKS), len(models.MEMBERS), len(models.LOANS), sum(l.returned is not None for l in models.HISTORY)), file=out)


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


def add_book_command(args, out):
    words, tags = [], []
    isbn = None
    rest = iter(args)
    for word in rest:
        if word == "--tag":
            tags.append(next(rest, ""))  # a missing value is an empty tag, which is refused
        elif word == "--isbn":
            isbn = next(rest, "")  # a missing value is not an isbn, which is refused
        else:
            words.append(word)
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn, tags)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def isbn_command(args, out):
    isbn = models.normalize_isbn(args[0]) if args else None
    book = next((b for b in models.BOOKS if b.isbn == isbn), None)
    if book is None:
        print("no such book", file=out)
        return 1
    print_books([book], out)


def add_member_command(args, out):
    args = list(args)
    email = None
    if "--email" in args:
        option = args.index("--email")
        email = args[option + 1] if option + 1 < len(args) else None
        args = args[:option] + args[option + 2:]
    try:
        member = models.add_member(" ".join(args), email)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


def as_number(text):
    """The text as an int, or the text itself when it is not one."""
    try:
        return int(text)
    except ValueError:
        return text


def rate_command(args, out):
    if len(args) != 2:
        print("usage: rate BOOK_ID STARS", file=out)
        return 1
    try:
        book = models.rate_book(as_number(args[0]), as_number(args[1]))
    except (ValueError, LookupError) as err:
        print(str(err), file=out)
        return 1
    print("book %d rated %.1f" % (book.id, models.book_rating(book.id)), file=out)


def top_command(args, out):
    books = models.top_books()
    if not books:
        print("no rated books", file=out)
        return
    print_books(books, out)


def holds_command(args, out):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        book_id = None
    if book_id is None or models.find_book(book_id) is None:
        print("no such book", file=out)
        return 1
    queue = models.holds_on(book_id)
    if not queue:
        print("no holds", file=out)
    for position, hold in enumerate(queue, 1):
        print("%d  member %d" % (position, hold.member_id), file=out)


def hold_command(args, out):
    try:
        body = {"book_id": int(args[0]), "member_id": int(args[1])}
    except (IndexError, ValueError):
        body = {}
    status, data = routes.create_hold(body, {})
    if status != 201:
        print(data["error"], file=out)
        return 1
    print("hold %d" % data["position"], file=out)


def overdue_command(args, out):
    try:
        found = models.overdue(args[0] if args else None)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    if not found:
        print("nothing is overdue", file=out)
        return 0
    for loan, days_late in found:
        print("book %d  member %d  due %s  %d days late"
              % (loan.book_id, loan.member_id, loan.due, days_late), file=out)


def renew_command(args, out):
    if not args:
        print("usage: renew BOOK_ID", file=out)
        return 1
    try:
        book_id = int(args[0])
    except ValueError:
        print("the book id is a number", file=out)
        return 1
    try:
        loan = models.renew(book_id)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("due %s" % loan.due, file=out)


def fines_command(args, out):
    owing = models.fines()
    if not owing:
        print("no fines", file=out)
        return 0
    for member in owing:
        print("%d  %s  %d" % (member.id, member.name, member.owes), file=out)


def pay_command(args, out):
    if len(args) < 2:
        print("usage: pay MEMBER_ID AMOUNT", file=out)
        return 1
    try:
        member_id = int(args[0])
    except ValueError:
        member_id = None
    try:
        amount = int(args[1])
    except ValueError:
        amount = args[1]  # not a number: the route says why
    status, data = routes.create_payment({"member_id": member_id, "amount": amount}, None)
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("member %d owes %d" % (data["id"], data["owes"]), file=out)
    return 0


def email_command(args, out):
    try:
        member = models.find_member(int(args[0]))
    except (IndexError, ValueError):
        member = None
    if member is None:
        print("no such member", file=out)
        return 1
    try:
        models.set_member_email(member, args[1])
    except (IndexError, ValueError) as err:
        print(str(err) if isinstance(err, ValueError) else "that is not an email address", file=out)
        return 1
    print("member %d has email %s" % (member.id, member.email), file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books: books [--sort title|author] [--available] [--tag WORD]"),
    "damaged": (damaged_command, "list damaged books"),
    "repair": (repair_command, "repair a book: repair ID"),
    "remove-book": (remove_book_command, "remove a book from the shelf: remove-book ID"),
    "rename-book": (rename_book_command, "change a book's title: rename-book ID TITLE..."),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and their number of books"),
    "tags": (tags_command, "list the tags and how many books have each"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "history": (history_command, "show a member's loan history: history MEMBER_ID"),
    "stats": (stats_command, "show library statistics"),
    "log": (log_command, "show the log, newest first: log [books|members|loans]"),
    "clear-log": (clear_log_command, "empty the log"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]"),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "rate": (rate_command, "rate a book: rate BOOK_ID STARS"),
    "top": (top_command, "list the top rated books"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE], DATE is YYYY-MM-DD, default today"),
    "renew": (renew_command, "renew a loan for more days: renew BOOK_ID"),
    "email": (email_command, "set a member email: email MEMBER_ID ADDRESS"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a suspended member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "fines": (fines_command, "list the members who owe money, the most first"),
    "pay": (pay_command, "pay part of a member's fine: pay MEMBER_ID AMOUNT"),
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
