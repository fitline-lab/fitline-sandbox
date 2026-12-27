"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models, routes


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        rating = models.book_rating(book)
        if rating is not None:
            line += " *%.1f" % rating
        if models.is_out(book.id):
            line += " (out)"
        if book.reference:
            line += " (reference)"
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
        print(line, file=out)


def split_tag_options(args):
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


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        rating = models.book_rating(book)
        if rating is not None:
            line += " *%.1f" % rating
        if models.is_out(book.id):
            line += " (out)"
        if book.reference:
            line += " (reference)"
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
        print(line, file=out)


def books_command(args, out):
    words, tags = split_tag_options(args)
    sort, available = None, None
    i = 0
    while i < len(words):
        if words[i] == "--sort":
            sort = words[i + 1] if i + 1 < len(words) else ""
            i += 2
        elif words[i] == "--available":
            available = "yes"
            i += 1
        elif words[i] == "--tag":
            tag = words[i + 1] if i + 1 < len(words) else ""
            i += 2
        else:
            print("unknown option: %s" % words[i], file=out)
            return 1
    try:
        books = models.select_books(sort=sort, available=available)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    if tags:
        tagged = {b.id for b in models.books_with_tag(tags[-1])}
        books = [b for b in books if b.id in tagged]
    print_books(books, out)


def rate_command(args, out):
    if len(args) != 2:
        print("usage: rate BOOK_ID STARS", file=out)
        return 1
    # Keep a value that is not a number as text: the route then refuses it.
    book_id, stars = (int(v) if v.isdigit() else v for v in args)
    status, data = routes.rate_book({"id": book_id, "stars": stars}, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("book %d rated %.1f" % (data["id"], data["rating"]), file=out)


def top_command(args, out):
    status, books = routes.top_books(None, {})
    if not books:
        print("no rated books", file=out)
        return 0
    print_books([models.find_book(b["id"]) for b in books], out)


def search_command(args, out):
    text = " ".join(args)
    if not text:
        print("search needs words: search WORDS...", file=out)
        return 1
    books = models.select_books(text=text)
    if not books:
        print("no books found", file=out)
        return 0
    print_books(books, out)


def authors_command(args, out):
    for author, count in models.authors():
        print("%s  %d" % (author, count), file=out)


def print_member(member, out):
    line = "%d  %s" % (member.id, member.name)
    if member.email:
        line += " <%s>" % member.email
    if member.suspended:
        line += " (suspended)"
    if member.owes > 0:
        line += " owes %d" % member.owes
    print(line, file=out)


def members_command(args, out):
    for member in models.MEMBERS:
        print_member(member, out)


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
    print("member %d %s" % (
        member.id, "suspended" if suspended else "can borrow again"), file=out)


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
    words, tags = split_tag_options(args)
    isbn = None
    if "--isbn" in words:
        at = words.index("--isbn")
        isbn = words[at + 1] if at + 1 < len(words) else ""
        words[at:at + 2] = []
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn, tags)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def isbn_command(args, out):
    book = models.find_book_by_isbn(" ".join(args))
    if book is None:
        print("no such book", file=out)
        return 1
    print_books([book], out)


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
        on = models.parse_date(args[0]) if args else models.today()
    except ValueError as err:
        print(str(err), file=out)
        return 1
    late = models.overdue(on)
    if not late:
        print("nothing is overdue", file=out)
    for loan, days_late in late:
        print("book %d  member %d  due %s  %d days late"
              % (loan.book_id, loan.member_id, loan.due, days_late), file=out)


def renew_command(args, out):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        print("the book is not out", file=out)
        return 1
    try:
        loan = models.renew(book_id)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("due %s" % loan.due, file=out)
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
        print(str(err), file=out)
        return 1
    print("member %d has email %s" % (member.id, member.email), file=out)


def tags_command(args, out):
    for tag, number in models.tag_counts():
        print("%s  %d" % (tag, number), file=out)


def references_command(args, out):
    books = [book for book in models.BOOKS if book.reference]
    if not books:
        print("no reference books", file=out)
    else:
        print_books(books, out)


def reference_command(args, out):
    return _set_reference_command(args, out, True)


def unreference_command(args, out):
    return _set_reference_command(args, out, False)


def fines_command(args, out):
    owing = models.members_owing()
    if not owing:
        print("no fines", file=out)
    for member in owing:
        print("%d  %s  %d" % (member.id, member.name, member.owes), file=out)


def _number_or_text(text):
    """The number that text spells, or text itself when it is not one."""
    try:
        return int(text)
    except (TypeError, ValueError):
        return text


def pay_command(args, out):
    from shelf import routes
    body = {
        "member_id": _number_or_text(args[0]) if len(args) > 0 else None,
        "amount": _number_or_text(args[1]) if len(args) > 1 else None,
    }
    status, data = routes.create_payment(body, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("member %d owes %d" % (data["id"], data["owes"]), file=out)


def _set_reference_command(args, out, reference):
    body = {}
    if args:
        try:
            body["id"] = int(args[0])
        except ValueError:
            body["id"] = args[0]
    status, data = routes.set_book_reference(
        dict(body, reference=reference), {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    book_id = data["id"]
    ending = "stays in the library" if reference else "can be lent"
    print("book %d %s" % (book_id, ending), file=out)


def log_command(args, out):
    if len(args) > 1 or (args and args[0] not in ("books", "members", "loans")):
        print("kind must be books, members or loans", file=out)
        return 1
    kind = args[0] if args else None
    entries = models.log_entries(kind)
    if not entries:
        print("the log is empty", file=out)
        return
    for entry in entries:
        print("%d  %s" % (entry.number, entry.what), file=out)


def clear_log_command(args, out):
    print("cleared %d entries" % models.clear_log(), file=out)


def holds_command(args, out):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        print("no such book", file=out)
        return 1
    if models.find_book(book_id) is None:
        print("no such book", file=out)
        return 1
    queue = models.holds_of(book_id)
    if not queue:
        print("no holds", file=out)
    for position, hold in enumerate(queue, 1):
        print("%d  member %d" % (position, hold.member_id), file=out)


def hold_command(args, out):
    try:
        book_id, member_id = int(args[0]), int(args[1])
    except (IndexError, ValueError):
        print("book_id and member_id are needed", file=out)
        return 1
    status, data = routes.create_hold({"book_id": book_id, "member_id": member_id}, {})
    if status != 201:
        print(data["error"], file=out)
        return 1
    print("hold %d" % data["position"], file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command,
              "list the books: books [--tag WORD] [--sort title|author] [--available]"),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and their number of books"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "tags": (tags_command, "list the tags in use and how many books have each"),
    "add-book": (add_book_command,
                 "add a book: add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]"),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "rate": (rate_command, "rate a book: rate BOOK_ID STARS"),
    "top": (top_command, "list the best rated books"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a suspended member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE], DATE is YYYY-MM-DD, default today"),
    "renew": (renew_command, "renew a loan, moving its due day later: renew BOOK_ID"),
    "reference": (reference_command, "make a book reference-only: reference ID"),
    "unreference": (unreference_command, "make a book lendable: unreference ID"),
    "references": (references_command, "list the reference books"),
    "fines": (fines_command, "list the members who owe fines, the most first"),
    "pay": (pay_command, "pay part of a member's fines: pay MEMBER_ID AMOUNT, AMOUNT in cents"),
    "log": (log_command, "show the log: log [books|members|loans]"),
    "clear-log": (clear_log_command, "clear the log"),
    "email": (email_command, "set a member email: email MEMBER_ID ADDRESS"),
    "holds": (holds_command, "list the holds on a book: holds BOOK_ID"),
    "hold": (hold_command, "wait for a book that is out: hold BOOK_ID MEMBER_ID"),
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
