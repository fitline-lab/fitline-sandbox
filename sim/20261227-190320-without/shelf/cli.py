"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import config, models, routes


def split_tags(args):
    """Split the --tag WORD options out of args: (the other words, the tags)."""
    words, tags = [], []
    i = 0
    while i < len(args):
        if args[i] == "--tag":
            tags.append(args[i + 1] if i + 1 < len(args) else "")
            i += 2
        else:
            words.append(args[i])
            i += 1
    return words, tags


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        rating, _ = models.rating_of(book.id)
        if rating is not None:
            line += " *%.1f" % rating
        if models.is_out(book.id):
            line += " (out)"
        if book.damage is not None:
            line += " (damaged)"
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
        print(line, file=out)


BOOKS_USAGE = "usage: books [--sort title|author] [--available]"


def books_command(args, out):
    sort, available, tag = None, None, None
    args = list(args)
    i = 0
    while i < len(args):
        if args[i] == "--sort" and i + 1 < len(args):
            sort = args[i + 1]
            i += 2
        elif args[i] == "--available":
            available = True
            i += 1
        elif args[i] == "--tag" and i + 1 < len(args):
            tag = args[i + 1].strip().lower()
            i += 2
        else:
            print(BOOKS_USAGE, file=out)
            return 2
    try:
        books = models.find_books(None, sort, available)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    if tag is not None:
        books = [b for b in books if tag in b.tags]
    print_books(books, out)


def _number(text):
    """The text as an int when it is one, else the text itself (the route then refuses it)."""
    try:
        return int(text)
    except ValueError:
        return text


def rate_command(args, out):
    if len(args) != 2:
        print("usage: python3 -m shelf.cli rate BOOK_ID STARS", file=out)
        return 1
    body = {"id": _number(args[0]), "stars": _number(args[1])}
    status, data = routes.create_rating(body, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("book %d rated %.1f" % (data["id"], data["rating"]), file=out)


def top_command(args, out):
    books = models.top_books(config.TOP_COUNT)
    if not books:
        print("no rated books", file=out)
        return 0
    print_books(books, out)


def tags_command(args, out):
    for tag, count in models.tag_counts():
        print("%s  %d" % (tag, count), file=out)


def search_command(args, out):
    books = models.find_books(" ".join(args))
    if not books:
        print("no books found", file=out)
        return 0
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


def fines_command(args, out):
    owing = models.owing_members()
    if not owing:
        print("no fines", file=out)
    for member in owing:
        print("%d  %s  %d" % (member.id, member.name, member.owes), file=out)


def whole_text(text):
    """The text as an int when it spells one, else the text itself (the route refuses it)."""
    try:
        return int(text)
    except ValueError:
        return text


def pay_command(args, out):
    if len(args) != 2:
        print("usage: pay MEMBER_ID AMOUNT", file=out)
        return 1
    member_id, amount = whole_text(args[0]), whole_text(args[1])
    status, data = routes.create_payment({"member_id": member_id, "amount": amount}, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("member %d owes %d" % (data["id"], data["owes"]), file=out)


def suspended_command(args, out):
    for member in models.MEMBERS:
        if member.suspended:
            print("%d  %s" % (member.id, member.name), file=out)


def set_suspended_command(args, out, suspended):
    try:
        member_id = int(args[0])
    except (IndexError, ValueError):
        print("no such member", file=out)
        return 1
    member = models.set_suspended(member_id, suspended)
    if member is None:
        print("no such member", file=out)
        return 1
    print("member %d %s" % (member.id, "suspended" if suspended else "can borrow again"), file=out)


def suspend_command(args, out):
    return set_suspended_command(args, out, True)


def unsuspend_command(args, out):
    return set_suspended_command(args, out, False)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)

def log_command(args, out):
    kind = args[0] if args else None
    if len(args) > 1 or (kind and kind not in ("books", "members", "loans")):
        print("kind must be books, members or loans", file=out)
        return 1
    entries = reversed(models.LOG)
    if kind:
        entries = (e for e in entries if models.log_kind(e) == kind)
    entries = list(entries)
    if not entries:
        print("the log is empty", file=out)
    for entry in entries:
        print("%d  %s" % (entry.number, entry.what), file=out)

def clear_log_command(args, out):
    print("cleared %d entries" % models.clear_log(), file=out)


def add_book_command(args, out):
    words, tags = split_tags(args)
    isbn = None
    if "--isbn" in words:
        index = words.index("--isbn")
        isbn = words[index + 1] if index + 1 < len(words) else ""
        words[index:index + 2] = []
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn=isbn, tags=tags)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def parse_book_id(args):
    """The book id that the first word of args spells, or None."""
    try:
        return int(args[0])
    except (IndexError, ValueError):
        return None


def remove_book_command(args, out):
    book_id = parse_book_id(args)
    try:
        models.remove_book(book_id)
    except KeyError:
        print("no such book", file=out)
        return 1
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("removed book %d" % book_id, file=out)


def rename_book_command(args, out):
    book_id = parse_book_id(args)
    try:
        models.update_book(book_id, {"title": " ".join(args[1:])})
    except KeyError:
        print("no such book", file=out)
        return 1
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("renamed book %d" % book_id, file=out)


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
    book.damage = None
    print("repaired book %d" % book.id, file=out)


def isbn_command(args, out):
    book = models.find_isbn(" ".join(args))
    if book is None:
        print("no such book", file=out)
        return 1
    print_books([book], out)


def add_member_command(args, out):
    args = list(args)
    email = None
    if "--email" in args:
        index = args.index("--email")
        email = args[index + 1] if index + 1 < len(args) else None
        del args[index:index + 2]
    try:
        member = models.add_member(" ".join(args), email)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


def email_command(args, out):
    member_id = int(args[0]) if args and args[0].isdigit() else None
    member = models.find_member(member_id)
    if member is None:
        print("no such member", file=out)
        return 1
    try:
        member.email = models.clean_email(args[1] if len(args) > 1 else None, member)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("member %d has email %s" % (member.id, member.email), file=out)
def overdue_command(args, out):
    on = args[0] if args else models.today_text()
    try:
        on = models.parse_date(on).isoformat()
    except ValueError as err:
        print(str(err), file=out)
        return 1
    late = models.overdue_loans(on)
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
    loan = models.find_loan(book_id)
    if loan is None:
        print("the book is not out", file=out)
        return 1
    if loan.renewals >= config.MAX_RENEWALS:
        print("no renewals left", file=out)
        return 1
    loan = models.renew(book_id)
    print("due %s" % loan.due, file=out)


def history_command(args, out):
    try:
        member_id = int(args[0])
    except (IndexError, ValueError):
        print("no such member", file=out)
        return 1
    if models.find_member(member_id) is None:
        print("no such member", file=out)
        return 1
    for record in models.history(member_id=member_id):
        end = "still out" if record.returned is None else "returned %s" % record.returned
        print("%s  book %d  %s" % (record.lent, record.book_id, end), file=out)


def stats_command(args, out):
    print("books %d  members %d  loans %d  returns %d"
          % (len(models.BOOKS), len(models.MEMBERS), len(models.LOANS), models.returns_count()),
          file=out)


def holds_command(args, out):
    if not args:
        print("usage: holds BOOK_ID", file=out)
        return 1
    try:
        book_id = int(args[0])
    except ValueError:
        print("no such book", file=out)
        return 1
    if models.find_book(book_id) is None:
        print("no such book", file=out)
        return 1
    queue = models.holds_for(book_id)
    if not queue:
        print("no holds", file=out)
    for position, hold in enumerate(queue, 1):
        print("%d  member %d" % (position, hold.member_id), file=out)


def hold_command(args, out):
    if len(args) < 2:
        print("usage: hold BOOK_ID MEMBER_ID", file=out)
        return 1
    try:
        book_id, member_id = int(args[0]), int(args[1])
    except ValueError:
        print("book id and member id must be numbers", file=out)
        return 1
    problem = models.hold_error(book_id, member_id)
    if problem is not None:
        print(problem[1], file=out)
        return 1
    position = models.add_hold(book_id, member_id)
    print("hold %d" % position, file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books: books [--sort title|author] [--available] [--tag WORD]"),
    "tags": (tags_command, "list the tags and how many books have each: tags"),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and their number of books"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "log": (log_command, "show the library log: log [books|members|loans]"),
    "clear-log": (clear_log_command, "clear the library log"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]..."),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "damaged": (damaged_command, "list damaged books"),
    "repair": (repair_command, "repair a book: repair ID"),
    "remove-book": (remove_book_command, "remove a book that is not out: remove-book ID"),
    "rename-book": (rename_book_command, "change a book's title: rename-book ID TITLE..."),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "rate": (rate_command, "rate a book from 1 to 5 stars: rate BOOK_ID STARS"),
    "top": (top_command, "list the best rated books"),
    "email": (email_command, "set a member's address: email MEMBER_ID ADDRESS"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE]"),
    "renew": (renew_command, "renew a loan: renew BOOK_ID"),
    "history": (history_command, "list the loans of a member, latest first: history MEMBER_ID"),
    "stats": (stats_command, "count the books, members, loans and returns: stats"),
    "holds": (holds_command, "list the holds on a book: holds BOOK_ID"),
    "hold": (hold_command, "put a member on the hold queue of a book: hold BOOK_ID MEMBER_ID"),
    "fines": (fines_command, "list the members who owe money"),
    "pay": (pay_command, "pay toward a member's fine: pay MEMBER_ID AMOUNT"),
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
