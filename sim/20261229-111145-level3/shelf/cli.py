"""The command line: python3 -m shelf.cli <command>."""

import sys
from urllib.parse import urlencode

from shelf import models, routes, server


def book_line(book):
    line = "%d  %s, by %s" % (book.id, book.title, book.author)
    if models.is_out(book.id):
        line += " (out)"
    if book.reference:
        line += " (reference)"
    if book.tags:
        line += " [%s]" % ", ".join(book.tags)
    rating, _ = models.rating_of(book.id)
    if rating is not None:
        line += " *%.1f" % rating
    return line


def print_books(books, out):
    for book in books:
        print(book_line(book), file=out)


def log_command(args, out):
    kind = args[0] if args else None
    try:
        entries = models.log_entries(kind)
    except ValueError as err:
        print(err, file=out)
        return 1
    if not entries:
        print("the log is empty", file=out)
        return
    for entry in entries:
        print("%d  %s" % (entry.number, entry.what), file=out)


def clear_log_command(args, out):
    print("cleared %d entries" % models.clear_log(), file=out)


def books_command(args, out):
    sort, available, tag = None, None, None
    args = list(args)
    while args:
        word = args.pop(0)
        if word == "--available":
            available = "yes"
        elif word == "--sort":
            sort = args.pop(0) if args else ""
        elif word == "--tag":
            tag = args.pop(0) if args else ""
        else:
            print("unknown option: %s" % word, file=out)
            return 2
    try:
        books = models.search_books(None, sort, available)
    except ValueError as err:
        print(err, file=out)
        return 1
    if tag is not None:
        books = models.filter_tag(books, tag)
    print_books(books, out)


def tags_command(args, out):
    for tag, count in models.tag_counts():
        print("%s  %d" % (tag, count), file=out)


def references_command(args, out):
    books = [book for book in models.BOOKS if book.reference]
    if not books:
        print("no reference books", file=out)
    else:
        print_books(books, out)


def search_command(args, out):
    books = models.search_books(" ".join(args))
    if not books:
        print("no books found", file=out)
        return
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
    return 0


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
    words, tags, isbn = [], [], None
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
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn, tags=tags)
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


def holds_command(args, out):
    status, data = server.dispatch("GET", "/holds?" + urlencode({"book_id": args[0] if args else ""}))
    if status != 200:
        print(data["error"], file=out)
        return 1
    if not data:
        print("no holds", file=out)
    for hold in data:
        print("%d  member %d" % (hold["position"], hold["member_id"]), file=out)
    return 0


def hold_command(args, out):
    ids = [whole_or_text(text) for text in args[:2]] + [None, None]
    status, data = server.dispatch("POST", "/holds", {"book_id": ids[0], "member_id": ids[1]})
    if status != 201:
        print(data["error"], file=out)
        return 1
    print("hold %d" % data["position"], file=out)
    return 0


def whole_or_text(text):
    """The text as a whole number, or the text itself when it is not one."""
    try:
        return int(text)
    except ValueError:
        return text


def rate_command(args, out):
    if len(args) != 2:
        print("usage: rate BOOK_ID STARS", file=out)
        return 2
    book_id, stars = whole_or_text(args[0]), whole_or_text(args[1])
    status, data = routes.rate_book({"id": book_id, "stars": stars}, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("book %d rated %.1f" % (data["id"], data["rating"]), file=out)


def top_command(args, out):
    books = models.top_books()
    if not books:
        print("no rated books", file=out)
        return 0
    print_books(books, out)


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


def overdue_command(args, out):
    on = None
    if args:
        try:
            on = models.parse_date(args[0])
        except ValueError as err:
            print(str(err), file=out)
            return 1
    late = models.overdue_loans(on)
    if not late:
        print("nothing is overdue", file=out)
        return 0
    for loan, days_late in late:
        print("book %d  member %d  due %s  %d days late"
              % (loan.book_id, loan.member_id, loan.due.isoformat(), days_late), file=out)
    return 0


def renew_command(args, out):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        print("book id must be a number", file=out)
        return 1
    try:
        loan = models.renew(book_id)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("due %s" % loan.due.isoformat(), file=out)
    return 0


def fines_command(args, out):
    owing = models.fines()
    if not owing:
        print("no fines", file=out)
        return 0
    for member in owing:
        print("%d  %s  %d" % (member.id, member.name, member.owes), file=out)
    return 0


def pay_command(args, out):
    try:
        member_id = int(args[0])
    except (IndexError, ValueError):
        member_id = None
    try:
        amount = int(args[1])
    except (IndexError, ValueError):
        amount = None
    try:
        member = models.pay(member_id, amount)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("member %d owes %d" % (member.id, member.owes), file=out)
    return 0


def reference_command(args, out):
    return change_reference(args, out, True)


def unreference_command(args, out):
    return change_reference(args, out, False)


def change_reference(args, out, reference):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        print("id is needed" if not args else "no such book", file=out)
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


def find_by_id(args):
    """The book whose id is the first argument, or None."""
    try:
        return models.find_book(int(args[0]))
    except (IndexError, ValueError):
        return None


def remove_book_command(args, out):
    book = find_by_id(args)
    if book is None:
        print("no such book", file=out)
        return 1
    try:
        models.remove_book(book)
    except ValueError as err:
        print(err, file=out)
        return 1
    print("removed book %d" % book.id, file=out)


def rename_book_command(args, out):
    book = find_by_id(args)
    if book is None:
        print("no such book", file=out)
        return 1
    try:
        models.update_book(book, title=" ".join(args[1:]))
    except ValueError as err:
        print(err, file=out)
        return 1
    print("renamed book %d" % book.id, file=out)


# The command table: name -> (function, help).
def history_command(args, out):
    if not args:
        print("not shown: member id is needed", file=out)
        return 1
    try:
        member_id = int(args[0])
    except ValueError:
        member_id = None
    if models.find_member(member_id) is None:
        print("no such member", file=out)
        return 1
    for entry in models.history(member_id=member_id):
        if entry.returned is None:
            end = "still out"
        else:
            end = "returned %s" % entry.returned.isoformat()
        print("%s  book %d  %s" % (entry.lent.isoformat(), entry.book_id, end), file=out)
    return 0


def stats_command(args, out):
    counts = models.library_counts()
    print("books %d  members %d  loans %d  returns %d"
          % (counts["books"], counts["members"], counts["loans"], counts["returns"]), file=out)


COMMANDS = {
    "books": (
        books_command,
        "list the books: books [--sort title|author] [--available] [--tag WORD]",
    ),
    "log": (log_command, "show the log, newest first: log [books|members|loans]"),
    "clear-log": (clear_log_command, "empty the log"),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and their number of books"),
    "rate": (rate_command, "rate a book from 1 to 5 stars: rate BOOK_ID STARS"),
    "top": (top_command, "list the best rated books"),
    "references": (references_command, "list the reference books"),
    "members": (members_command, "list the members"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a suspended member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "loans": (loans_command, "list the books that are out"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE]"),
    "renew": (renew_command, "renew a loan: renew BOOK_ID"),
    "tags": (tags_command, "list the tags with the number of books: tags"),
    "fines": (fines_command, "list the members who owe money, the most first: fines"),
    "pay": (pay_command, "take money off what a member owes: pay MEMBER_ID AMOUNT"),
    "add-book": (
        add_book_command,
        "add a book: add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]",
    ),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "holds": (holds_command, "list the holds on a book: holds BOOK_ID"),
    "hold": (hold_command, "hold a book that is out for a member: hold BOOK_ID MEMBER_ID"),
    "email": (email_command, "set a member email: email MEMBER_ID ADDRESS"),
    "reference": (reference_command, "make a book reference: reference ID"),
    "unreference": (unreference_command, "make a book lendable: unreference ID"),
    "remove-book": (remove_book_command, "remove a book from the library: remove-book ID"),
    "rename-book": (
        rename_book_command,
        "change the title of a book: rename-book ID TITLE...",
    ),
    "history": (
        history_command,
        "list the loans of a member, latest first: history MEMBER_ID",
    ),
    "stats": (
        stats_command,
        "show the numbers of books, members, loans and returns: stats",
    ),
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
