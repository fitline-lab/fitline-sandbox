"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models, routes, server


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        if models.is_out(book.id):
            line += " (out)"
        if book.reference:
            line += " (reference)"
        if book.damage is not None:
            line += " (damaged)"
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
        rating, _ = models.book_rating(book.id)
        if rating is not None:
            line += " *%.1f" % rating
        print(line, file=out)


def split_tag_options(args):
    """Return (words, tags): the words that are not options, and the words given
    with --tag. tags is None when a --tag has no word after it."""
    words, tags = [], []
    rest = iter(args)
    for arg in rest:
        if arg == "--tag":
            value = next(rest, None)
            if value is None:
                return words, None
            tags.append(value)
        else:
            words.append(arg)
    return words, tags


def rate_command(args, out):
    if len(args) != 2:
        print("usage: rate BOOK_ID STARS", file=out)
        return 2
    # Text that is not a number goes on as it is, and the route refuses it.
    book_id, stars = args
    try:
        book_id = int(book_id)
    except ValueError:
        pass
    try:
        stars = int(stars)
    except ValueError:
        pass
    status, data = routes.rate_book({"id": book_id, "stars": stars}, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("book %d rated %.1f" % (data["id"], data["rating"]), file=out)


def top_command(args, out):
    _, data = routes.top_books(None, {})
    if not data:
        print("no rated books", file=out)
        return
    print_books([models.find_book(item["id"]) for item in data], out)


def books_command(args, out):
    words, tags = split_tag_options(args)
    if tags is None or len(tags) > 1:
        print("usage: books [--sort title|author] [--available] [--tag WORD]", file=out)
        return 2
    sort, available = None, None
    words = list(words)
    while words:
        word = words.pop(0)
        if word == "--available":
            available = True
        elif word == "--sort" and words:
            sort = words.pop(0)
        else:
            print("unknown option: %s" % word, file=out)
            return 2
    if sort is not None and sort not in ("title", "author"):
        print("sort must be title or author", file=out)
        return 1
    books = models.search_books(sort=sort, available=available)
    if tags:
        tagged = {b.id for b in models.books_with_tag(tags[0])}
        books = [b for b in books if b.id in tagged]
    print_books(books, out)


def search_command(args, out):
    books = models.search_books(" ".join(args))
    if not books:
        print("no books found", file=out)
    print_books(books, out)


def authors_command(args, out):
    for name, count in models.authors():
        print("%s  %d" % (name, count), file=out)


def tags_command(args, out):
    for tag, number in models.tag_counts():
        print("%s  %d" % (tag, number), file=out)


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
    if not args:
        print("id is needed", file=out)
        return 1
    try:
        member_id = int(args[0])
    except ValueError:
        print("no such member", file=out)
        return 1
    member = models.set_suspended(member_id, suspended)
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


def suspended_command(args, out):
    for member in sorted(models.MEMBERS, key=lambda m: m.id):
        if member.suspended:
            print("%d  %s" % (member.id, member.name), file=out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def references_command(args, out):
    books = [book for book in models.BOOKS if book.reference]
    if not books:
        print("no reference books", file=out)
    else:
        print_books(books, out)


def add_book_command(args, out):
    words, tags = split_tag_options(args)
    isbn = None
    if "--isbn" in words:
        index = words.index("--isbn")
        isbn = words[index + 1] if index + 1 < len(words) else None
        words = words[:index]
    title, author = (words + ["", ""])[:2]
    try:
        if tags is None:
            raise ValueError("tags must be a list of words")
        book = models.add_book(title, author, isbn, tags)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    models.log("added book %d" % book.id)
    print("added book %d" % book.id, file=out)


def isbn_command(args, out):
    try:
        isbn = models.normalize_isbn(" ".join(args))
    except ValueError:
        isbn = None
    book = models.find_isbn(isbn) if isbn else None
    if book is None:
        print("no such book", file=out)
        return 1
    print_books([book], out)


def log_command(args, out):
    kind = args[0] if args else None
    if kind not in (None, "books", "members", "loans"):
        print("kind must be books, members or loans", file=out)
        return 1
    entries = list(reversed(models.LOG))
    if kind == "books":
        entries = [e for e in entries if e.what.startswith("added book")]
    elif kind == "members":
        entries = [e for e in entries if e.what.startswith("added member")]
    elif kind == "loans":
        entries = [e for e in entries if e.what.startswith("lent book") or e.what.startswith("book ")]
    if not entries:
        print("the log is empty", file=out)
    else:
        for entry in entries:
            print("%d  %s" % (entry.number, entry.what), file=out)


def clear_log_command(args, out):
    print("cleared %d entries" % models.clear_log(), file=out)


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
    models.log("added member %d" % member.id)
    print("added member %d" % member.id, file=out)


def email_command(args, out):
    member_id = int(args[0]) if args else None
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

def change_reference_command(args, out, reference):
    book_id = args[0] if args else None
    from shelf import routes
    status, result = routes.set_book_reference({"id": book_id, "reference": reference}, {})
    if status != 200:
        print(result["error"], file=out)
        return 1
    if reference:
        print("book %s stays in the library" % book_id, file=out)
    else:
        print("book %s can be lent" % book_id, file=out)


def reference_command(args, out):
    return change_reference_command(args, out, True)


def unreference_command(args, out):
    return change_reference_command(args, out, False)


def parse_id(text):
    try:
        return int(text)
    except ValueError:
        return None


def holds_command(args, out):
    if not args:
        print("book id is needed", file=out)
        return 1
    book_id = parse_id(args[0])
    if book_id is None or models.find_book(book_id) is None:
        print("no such book", file=out)
        return 1
    queue = models.holds_on(book_id)
    if not queue:
        print("no holds", file=out)
    for position, hold in enumerate(queue, start=1):
        print("%d  member %d" % (position, hold.member_id), file=out)


def hold_command(args, out):
    if len(args) < 2:
        print("book id and member id are needed", file=out)
        return 1
    body = {"book_id": parse_id(args[0]), "member_id": parse_id(args[1])}
    status, data = server.dispatch("POST", "/holds", body)
    if status != 201:
        print(data["error"], file=out)
        return 1
    print("hold %d" % data["position"], file=out)


def overdue_command(args, out):
    on = models.day_or_today(args[0] if args else None)
    if on is None:
        print("on must be a date, YYYY-MM-DD", file=out)
        return 1
    late = models.overdue(on)
    if not late:
        print("nothing is overdue", file=out)
        return
    for loan, days in late:
        print("book %d  member %d  due %s  %d days late"
              % (loan.book_id, loan.member_id, loan.due, days), file=out)


def fines_command(args, out):
    owing = models.members_owing()
    if not owing:
        print("no fines", file=out)
    for member in owing:
        print("%d  %s  %d" % (member.id, member.name, member.owes), file=out)


def pay_command(args, out):
    if len(args) < 2:
        print("member id and amount are needed", file=out)
        return 1
    body = {"member_id": parse_id(args[0]), "amount": parse_id(args[1])}
    status, data = server.dispatch("POST", "/payments", body)
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("member %d owes %d" % (data["id"], data["owes"]), file=out)


def renew_command(args, out):
    if not args:
        print("not renewed: BOOK_ID is needed", file=out)
        return 1
    try:
        book_id = int(args[0])
    except ValueError:
        print("not renewed: BOOK_ID must be a number", file=out)
        return 1
    try:
        loan = models.renew(book_id)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("due %s" % loan.due, file=out)


def history_command(args, out):
    if not args:
        print("member id is needed", file=out)
        return 1
    member_id = parse_id(args[0])
    if member_id is None or models.find_member(member_id) is None:
        print("no such member", file=out)
        return 1
    for entry in models.history(member_id=member_id):
        end = "still out" if entry.returned is None else "returned %s" % entry.returned
        print("%s  book %d  %s" % (entry.lent, entry.book_id, end), file=out)


def remove_book_command(args, out):
    book_id = parse_id(args[0]) if args else None
    status, data = server.dispatch("POST", "/books/remove", {"id": book_id})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("removed book %d" % data["id"], file=out)


def rename_book_command(args, out):
    book_id = parse_id(args[0]) if args else None
    title = " ".join(args[1:])
    status, data = server.dispatch("POST", "/books/update", {"id": book_id, "title": title})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("renamed book %d" % data["id"], file=out)


def stats_command(args, out):
    print("books %d  members %d  loans %d  returns %d"
          % (len(models.BOOKS), len(models.MEMBERS), len(models.LOANS), models.count_returns()),
          file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books: books [--sort title|author] [--available] [--tag WORD]"),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and their book counts"),
    "references": (references_command, "list the reference books"),
    "damaged": (damaged_command, "list damaged books"),
    "repair": (repair_command, "repair a book: repair ID"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "tags": (tags_command, "list the tags, each with the number of books that have it"),
    "add-book": (
        add_book_command,
        "add a book: add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]",
    ),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "rate": (rate_command, "rate a book from 1 to 5 stars: rate BOOK_ID STARS"),
    "top": (top_command, "list the best rated books"),
    "email": (email_command, "set a member email: email MEMBER_ID ADDRESS"),
    "reference": (reference_command, "make a book stay in the library: reference ID"),
    "unreference": (unreference_command, "make a book lendable: unreference ID"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "log": (log_command, "show the log: log [KIND]"),
    "clear-log": (clear_log_command, "clear the log"),
    "holds": (holds_command, "list the holds on a book: holds BOOK_ID"),
    "hold": (hold_command, "put a hold on a book: hold BOOK_ID MEMBER_ID"),
    "fines": (fines_command, "list the members who owe money, the most first"),
    "pay": (pay_command, "take money off what a member owes: pay MEMBER_ID AMOUNT"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE]"),
    "renew": (renew_command, "renew a loan, moving its due day on: renew BOOK_ID"),
    "history": (history_command, "list the loans of a member, latest first: history MEMBER_ID"),
    "stats": (stats_command, "show the library numbers: stats"),
    "remove-book": (remove_book_command, "remove a book from the library: remove-book ID"),
    "rename-book": (rename_book_command, "change the title of a book: rename-book ID TITLE..."),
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
