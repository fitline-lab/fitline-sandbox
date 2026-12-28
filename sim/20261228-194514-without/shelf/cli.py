"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models, routes


def split_tags(args):
    """Split the --tag WORD options from the other words. Return (words, tags).

    Raise ValueError when a --tag has no word after it.
    """
    words, tags = [], []
    rest = iter(args)
    for arg in rest:
        if arg == "--tag":
            word = next(rest, None)
            if word is None:
                raise ValueError("--tag needs a word")
            tags.append(word)
        else:
            words.append(arg)
    return words, tags


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        if book.rating is not None:
            line += " *%.1f" % book.rating
        if models.is_out(book.id):
            line += " (out)"
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
        print(line, file=out)


def books_command(args, out):
    sort, available, tags = None, None, []
    words = list(args)
    while words:
        word = words.pop(0)
        if word == "--sort":
            sort = words.pop(0) if words else ""
        elif word == "--available":
            available = True
        elif word == "--tag":
            if not words:
                print("not listed: --tag needs a word", file=out)
                return 2
            tags.append(words.pop(0))
        else:
            print("unknown option: %s" % word, file=out)
            return 2
    if len(tags) > 1:
        print("not listed: give one --tag WORD", file=out)
        return 2
    try:
        books = models.select_books(None, sort, available, tags[0] if tags else None)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print_books(books, out)


def tags_command(args, out):
    for tag, count in models.tag_counts():
        print("%s  %d" % (tag, count), file=out)


def top_command(args, out):
    books = models.top_books()
    if not books:
        print("no rated books", file=out)
        return
    print_books(books, out)


def search_command(args, out):
    books = models.select_books(text=" ".join(args))
    if not books:
        print("no books found", file=out)
        return
    print_books(books, out)


def rate_command(args, out):
    def number(text):
        # Keep the text when it is not a whole number; the route refuses it.
        try:
            return int(text)
        except (TypeError, ValueError):
            return text

    book_id, stars = (list(args) + [None, None])[:2]
    status, data = routes.rate_book({"id": number(book_id), "stars": number(stars)}, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("book %d rated %.1f" % (data["id"], data["rating"]), file=out)


def remove_book_command(args, out):
    book_id = int(args[0]) if args and args[0].isdigit() else (args[0] if args else None)
    status, data = routes.remove_book({"id": book_id}, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("removed book %d" % data["id"], file=out)


def rename_book_command(args, out):
    book_id = int(args[0]) if args and args[0].isdigit() else (args[0] if args else None)
    title = " ".join(args[1:])
    status, data = routes.update_book({"id": book_id, "title": title}, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("renamed book %d" % data["id"], file=out)


def authors_command(args, out):
    for name, count in models.authors():
        print("%s  %d" % (name, count), file=out)


def members_command(args, out):
    for member in models.MEMBERS:
        line = "%d  %s" % (member.id, member.name)
        if member.owes > 0:
            line += " owes %d" % member.owes
        if member.email:
            line += " <%s>" % member.email
        if member.suspended:
            line += " (suspended)"
        print(line, file=out)


def suspended_command(args, out):
    for member in models.MEMBERS:
        if member.suspended:
            print("%d  %s" % (member.id, member.name), file=out)


def set_suspended_command(args, out, suspended):
    if not args:
        print("usage: %s ID" % ("suspend" if suspended else "unsuspend"), file=out)
        return 2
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
    return set_suspended_command(args, out, True)


def unsuspend_command(args, out):
    return set_suspended_command(args, out, False)


def fines_command(args, out):
    owing = models.fines()
    if not owing:
        print("no fines", file=out)
    for member in owing:
        print("%d  %s  %d" % (member.id, member.name, member.owes), file=out)


def pay_command(args, out):
    if len(args) != 2:
        print("usage: pay MEMBER_ID AMOUNT", file=out)
        return 2
    # Pass a value that is not a number on as it is: models.pay refuses it
    # with the same message as POST /payments.
    try:
        member_id = int(args[0])
    except ValueError:
        member_id = args[0]
    try:
        amount = int(args[1])
    except ValueError:
        amount = args[1]
    try:
        member = models.pay(member_id, amount)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("member %d owes %d" % (member.id, member.owes), file=out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def overdue_command(args, out):
    try:
        day = None if not args else models.parse_day(args[0])
    except ValueError as err:
        print(str(err), file=out)
        return 1
    late = models.overdue(day)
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
        return 2
    try:
        loan = models.renew(book_id)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("due %s" % loan.due.isoformat(), file=out)


def add_book_command(args, out):
    try:
        words, tags = split_tags(args)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    isbn = None
    if "--isbn" in words:
        position = words.index("--isbn")
        isbn = words[position + 1] if position + 1 < len(words) else ""
        del words[position:position + 2]
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn, tags)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def isbn_command(args, out):
    book = models.find_isbn(args[0] if args else None)
    if book is None:
        print("no such book", file=out)
        return 1
    print_books([book], out)


def history_command(args, out):
    if not args:
        print("usage: history MEMBER_ID", file=out)
        return 2
    try:
        member = models.find_member(int(args[0]))
    except ValueError:
        member = None
    if member is None:
        print("no such member", file=out)
        return 1
    for record in models.history(member_id=member.id):
        if record.returned is None:
            end = "still out"
        else:
            end = "returned %s" % record.returned.isoformat()
        print("%s  book %d  %s" % (record.lent.isoformat(), record.book_id, end), file=out)


def stats_command(args, out):
    books, members, loans, returns = models.counts()
    print("books %d  members %d  loans %d  returns %d" % (books, members, loans, returns), file=out)


def add_member_command(args, out):
    words = list(args)
    email = None
    if "--email" in words:
        option = words.index("--email")
        if option + 1 < len(words):
            email = words[option + 1]
            del words[option:option + 2]
        else:
            del words[option:]
    try:
        member = models.add_member(" ".join(words), email)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


def holds_command(args, out):
    if not args:
        print("usage: holds BOOK_ID", file=out)
        return 2
    try:
        book_id = int(args[0])
    except ValueError:
        book_id = None
    if book_id is None or models.find_book(book_id) is None:
        print("no such book", file=out)
        return 1
    holds = models.holds_of(book_id)
    if not holds:
        print("no holds", file=out)
    for position, hold in enumerate(holds, 1):
        print("%d  member %d" % (position, hold.member_id), file=out)


def hold_command(args, out):
    try:
        book_id, member_id = int(args[0]), int(args[1])
    except (IndexError, ValueError):
        print("usage: hold BOOK_ID MEMBER_ID", file=out)
        return 2
    status, data = routes.create_hold({"book_id": book_id, "member_id": member_id}, {})
    if status != 201:
        print(data["error"], file=out)
        return 1
    print("hold %d" % data["position"], file=out)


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


def log_command(args, out):
    kind = args[0] if args else None
    if kind is not None and kind not in ("books", "members", "loans"):
        print("kind must be books, members or loans", file=out)
        return 1
    entries = models.list_log(kind)
    if not entries:
        print("the log is empty", file=out)
    for entry in entries:
        print("%d  %s" % (entry.number, entry.what), file=out)


def clear_log_command(args, out):
    print("cleared %d entries" % models.clear_log(), file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command,
              "list the books: books [--tag WORD] [--sort title|author] [--available]"),
    "top": (top_command, "list the best rated books"),
    "rate": (rate_command, "rate a book: rate BOOK_ID STARS"),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "remove-book": (remove_book_command, "remove a book from the shelf: remove-book ID"),
    "rename-book": (rename_book_command, "change the title of a book: rename-book ID TITLE..."),
    "authors": (authors_command, "list the authors with their number of books"),
    "members": (members_command, "list the members"),
    "suspended": (suspended_command, "list the suspended members"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a suspended member borrow again: unsuspend ID"),
    "loans": (loans_command, "list the books that are out"),
    "tags": (tags_command, "list the tags with the number of books: tags"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE], DATE is YYYY-MM-DD, default today"),
    "renew": (renew_command, "renew a loan: renew BOOK_ID"),
    "add-book": (add_book_command,
                 "add a book: add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]..."),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME... [--email ADDRESS]"),
    "email": (email_command, "set a member email: email MEMBER_ID ADDRESS"),
    "log": (log_command, "show the log: log [books|members|loans]"),
    "clear-log": (clear_log_command, "clear the log"),
    "history": (history_command, "list the loans of a member, latest first: history MEMBER_ID"),
    "stats": (stats_command, "count the books, members, loans and returns"),
    "holds": (holds_command, "list the holds on a book, the next first: holds BOOK_ID"),
    "hold": (hold_command, "put a member on hold for a book: hold BOOK_ID MEMBER_ID"),
    "fines": (fines_command, "list the members who owe money, the most first"),
    "pay": (pay_command, "pay part of a member's debt, in cents: pay MEMBER_ID AMOUNT"),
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
