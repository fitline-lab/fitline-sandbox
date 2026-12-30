"""The command line: python3 -m shelf.cli <command>."""

import sys
from urllib.parse import urlencode

from shelf import config, models, server


def book_line(book):
    line = "%d  %s, by %s" % (book.id, book.title, book.author)
    if book.tags:
        line += " [%s]" % ", ".join(book.tags)
    if models.find_loan(book.id) is not None:
        line += " (out)"
    if book.reference:
        line += " (reference)"
    rating, _ = models.rating_stats(book.id)
    if rating is not None:
        line += " *%.1f" % rating
    return line


def print_books(books, out):
    for book in books:
        line = book_line(book)
        if book.damage is not None:
            line += " (damaged)"
        print(line, file=out)


def _int_or_none(text):
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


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


def books_command(args, out):
    args, wanted = split_tag_options(args)
    if "" in wanted:
        print("usage: books [--tag WORD]", file=out)
        return 2
    sort = None
    available = None
    words = []
    iterator = iter(args)
    for arg in iterator:
        if arg == "--sort":
            sort = next(iterator, "")
        elif arg == "--available":
            available = True
        else:
            words.append(arg)
    if words:
        print("unknown option: %s" % words[0], file=out)
        return 1
    try:
        books = models.find_books(sort=sort, available=available)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    books = [book for book in books
             if all(models.has_tag(book, tag) for tag in wanted)]
    print_books(books, out)


def tags_command(args, out):
    for tag, count in models.tag_counts():
        print("%s  %d" % (tag, count), file=out)


def search_command(args, out):
    books = models.find_books(text=" ".join(args))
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
        if getattr(member, "suspended", False):
            line += " (suspended)"
        if member.email:
            line += " <%s>" % member.email
        if member.owes > 0:
            line += " owes %d" % member.owes
        print(line, file=out)


def suspended_command(args, out):
    for member in models.MEMBERS:
        if member.suspended:
            print("%d  %s" % (member.id, member.name), file=out)


def change_suspension(args, flag, out):
    """Suspend (flag True) or unsuspend (flag False) the member named by args[0]."""
    member = None
    if args and args[0].isdigit():
        member = models.suspend(int(args[0]), flag)
    if member is None:
        print("no such member", file=out)
        return 1
    if flag:
        print("member %d suspended" % member.id, file=out)
    else:
        print("member %d can borrow again" % member.id, file=out)


def suspend_command(args, out):
    return change_suspension(args, True, out)


def unsuspend_command(args, out):
    return change_suspension(args, False, out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def references_command(args, out):
    books = [book for book in models.BOOKS if book.reference]
    if not books:
        print("no reference books", file=out)
        return
    print_books(books, out)


def reference_command(args, out):
    try:
        book_id = int(args[0]) if args else None
        book = models.set_reference(book_id, True)
    except ValueError as err:
        message = "no such book" if args and args[0] else str(err)
        print(message, file=out)
        return 1
    except TypeError as err:
        print(str(err), file=out)
        return 1
    print("book %d stays in the library" % book.id, file=out)


def unreference_command(args, out):
    try:
        book_id = int(args[0]) if args else None
        book = models.set_reference(book_id, False)
    except ValueError as err:
        message = "no such book" if args and args[0] else str(err)
        print(message, file=out)
        return 1
    except TypeError as err:
        print(str(err), file=out)
        return 1
    print("book %d can be lent" % book.id, file=out)


def add_book_command(args, out):
    words, tags = split_tag_options(args)
    isbn = None
    if "--isbn" in words:
        index = words.index("--isbn")
        isbn = words[index + 1] if index + 1 < len(words) else None
        del words[index:index + 2]
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn, tags)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def isbn_command(args, out):
    try:
        isbn = models.normalize_isbn(args[0])
    except (IndexError, ValueError):
        print("no such book", file=out)
        return 1
    book = next((b for b in models.BOOKS if b.isbn == isbn), None)
    if book is None:
        print("no such book", file=out)
        return 1
    print_books([book], out)


def damaged_command(args, out):
    damaged = [b for b in models.BOOKS if b.damage is not None]
    if not damaged:
        print("no damaged books", file=out)
    else:
        print_books(damaged, out)


def repair_command(args, out):
    try:
        book = models.repair(int(args[0]))
    except (IndexError, ValueError, LookupError) as err:
        print(str(err) if not isinstance(err, ValueError) or str(err) == "the book is not damaged" else "no such book", file=out)
        return 1
    print("repaired book %d" % book.id, file=out)


def holds_command(args, out):
    book_id = args[0] if args else ""
    status, data = server.dispatch("GET", "/holds?" + urlencode({"book_id": book_id}))
    if status != 200:
        print(data["error"], file=out)
        return 1
    if not data:
        print("no holds", file=out)
    for hold in data:
        print("%d  member %d" % (hold["position"], hold["member_id"]), file=out)


def hold_command(args, out):
    ids = [int(a) if a.isdigit() else a for a in args[:2]]
    book_id, member_id = (ids + [None, None])[:2]
    status, data = server.dispatch("POST", "/holds", {"book_id": book_id, "member_id": member_id})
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


def rate_command(args, out):
    words = list(args) + [None, None]
    book_id, stars = _int_or_none(words[0]), _int_or_none(words[1])
    try:
        book = models.rate_book(book_id, stars)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    rating, _ = models.rating_stats(book.id)
    print("book %d rated %.1f" % (book.id, rating), file=out)


def top_command(args, out):
    books = models.top_books()
    if not books:
        print("no rated books", file=out)
        return 0
    print_books(books, out)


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
    for loan, days_late in late:
        print("book %d  member %d  due %s  %d days late" %
              (loan.book_id, loan.member_id, loan.due, days_late), file=out)


def renew_command(args, out):
    if not args:
        print("usage: renew BOOK_ID", file=out)
        return 2
    try:
        book_id = int(args[0])
    except ValueError as err:
        print("book id must be a number", file=out)
        return 1
    try:
        loan = models.renew(book_id)
    except ValueError as err:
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
    except (ValueError, IndexError) as err:
        print(str(err), file=out)
        return 1
    print("member %d has email %s" % (member.id, member.email), file=out)


def remove_book_command(args, out):
    book_id = int(args[0]) if args and args[0].isdigit() else None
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
    book_id = int(args[0]) if args and args[0].isdigit() else None
    title = " ".join(args[1:])
    try:
        book = models.update_book(book_id, {"title": title})
    except ValueError as err:
        print(str(err), file=out)
        return 1
    if book is None:
        print("no such book", file=out)
        return 1
    print("renamed book %d" % book.id, file=out)


def log_command(args, out):
    kind = args[0] if args else None
    try:
        entries = models.log_entries(kind)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    if not entries:
        print("the log is empty", file=out)
        return 0
    for entry in entries:
        print("%d  %s" % (entry.number, entry.what), file=out)


def clear_log_command(args, out):
    print("cleared %d entries" % models.clear_log(), file=out)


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
        return 2
    member = models.find_member(int(args[0])) if args[0].isdigit() else None
    if member is None:
        print("no such member", file=out)
        return 1
    amount = int(args[1]) if args[1].isdigit() else None
    try:
        models.take_payment(member, amount)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("member %d owes %d" % (member.id, member.owes), file=out)


def history_command(args, out):
    if not args:
        print("usage: history MEMBER_ID", file=out)
        return 2
    member_id = int(args[0]) if args[0].isdigit() else None
    if models.find_member(member_id) is None:
        print("no such member", file=out)
        return 1
    for loan in models.history(member_id=member_id):
        state = "returned %s" % loan.returned if loan.returned else "still out"
        print("%s  book %d  %s" % (loan.lent, loan.book_id, state), file=out)


def stats_command(args, out):
    print("books %d  members %d  loans %d  returns %d"
          % (len(models.BOOKS), len(models.MEMBERS), len(models.LOANS), models.returns_count()),
          file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books: books [--sort title|author] [--available] [--tag WORD]"),
    "damaged": (damaged_command, "list damaged books"),
    "repair": (repair_command, "repair a book: repair ID"),
    "tags": (tags_command, "list the tags and how many books have each"),
    "members": (members_command, "list the members"),
    "log": (log_command, "show the log, newest first: log [books|members|loans]"),
    "clear-log": (clear_log_command, "empty the log"),
    "history": (history_command, "show a member's loans, latest first: history MEMBER_ID"),
    "stats": (stats_command, "show the numbers of books, members, loans and returns"),
    "loans": (loans_command, "list the books that are out"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]"),
    "add-member": (add_member_command, "add a member: add-member NAME [--email ADDRESS]"),
    "email": (email_command, "set a member email: email MEMBER_ID ADDRESS"),
    "rate": (rate_command, "rate a book from 1 to 5 stars: rate BOOK_ID STARS"),
    "top": (top_command, "list the best rated books"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE]"),
    "renew": (renew_command, "renew a loan: renew BOOK_ID"),
    "reference": (reference_command, "make a book reference: reference ID"),
    "unreference": (unreference_command, "make a book lendable: unreference ID"),
    "references": (references_command, "list the reference books"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a suspended member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "fines": (fines_command, "list the members who owe money, the most first"),
    "pay": (pay_command, "record a payment: pay MEMBER_ID AMOUNT"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE]"),
    "renew": (renew_command, "renew a loan: renew BOOK_ID"),
    "rate": (rate_command, "rate a book from 1 to 5 stars: rate BOOK_ID STARS"),
    "top": (top_command, "list the best rated books"),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and their number of books"),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "remove-book": (remove_book_command, "remove a book from the shelf: remove-book ID"),
    "rename-book": (
        rename_book_command,
        "change a book's title: rename-book ID TITLE...",
    ),
    "holds": (holds_command, "list the holds on a book: holds BOOK_ID"),
    "hold": (hold_command, "put a member on a book's hold queue: hold BOOK_ID MEMBER_ID"),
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
