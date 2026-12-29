"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models
from shelf import routes


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        if models.book_is_out(book):
            line += " (out)"
        if book.reference:
            line += " (reference)"
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
        rating, _ = models.rating_of(book)
        if rating is not None:
            line += " *%.1f" % rating
        print(line, file=out)


def take_tags(args):
    """Split args into the words and the tags given with --tag WORD.

    A --tag with no word after it gives None in the tags, which is not a word.
    """
    words, tags = [], []
    args = list(args)
    while args:
        arg = args.pop(0)
        if arg == "--tag":
            tags.append(args.pop(0) if args else None)
        else:
            words.append(arg)
    return words, tags


def books_command(args, out):
    sort, available, tags = None, None, []
    args = list(args)
    while args:
        word = args.pop(0)
        if word == "--sort" or word.startswith("--sort="):
            if word == "--sort":
                sort = args.pop(0) if args else None
            else:
                sort = word[len("--sort="):]
            if sort not in ("title", "author"):
                print("sort must be title or author", file=out)
                return 1
        elif word == "--available":
            available = True
        elif word == "--tag":
            if not args:
                print("usage: books [--tag WORD]", file=out)
                return 2
            tags.append(args.pop(0).strip().lower())
        else:
            print("unknown option: %s" % word, file=out)
            return 1
    books = models.select_books(sort=sort, available=available)
    for tag in tags:
        books = [b for b in books if tag in b.tags]
    print_books(books, out)


def history_command(args, out):
    if not args:
        print("usage: history MEMBER_ID", file=out)
        return 2
    member = find_member_arg(args)
    if member is None:
        print("no such member", file=out)
        return 1
    for entry in models.history(member_id=member.id):
        line = "%s  book %d  " % (entry.lent.isoformat(), entry.book_id)
        if entry.returned is None:
            line += "still out"
        else:
            line += "returned %s" % entry.returned.isoformat()
        print(line, file=out)


def stats_command(args, out):
    numbers = models.counts()
    print("books %d  members %d  loans %d  returns %d" % (
        numbers["books"], numbers["members"], numbers["loans"], numbers["returns"],
    ), file=out)


def search_command(args, out):
    books = models.select_books(text=" ".join(args))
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
        if member.owes:
            line += " owes %d" % member.owes
        print(line, file=out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def references_command(args, out):
    if not models.REFERENCE_BOOKS:
        print("no reference books", file=out)
    else:
        print_books(models.REFERENCE_BOOKS, out)


def reference_command(args, out):
    value = args[0] if args else None
    try:
        value = int(value) if value is not None else None
    except ValueError:
        pass
    status, data = routes.set_book_reference({"id": value}, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("book %d stays in the library" % value, file=out)


def unreference_command(args, out):
    value = args[0] if args else None
    try:
        value = int(value) if value is not None else None
    except ValueError:
        pass
    status, data = routes.set_book_reference(
        {"id": value, "reference": False}, {}
    )
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("book %d can be lent" % value, file=out)


def add_book_command(args, out):
    words, tags = take_tags(args)
    isbn = None
    if "--isbn" in words:
        index = words.index("--isbn")
        isbn = words[index + 1] if index + 1 < len(words) else ""
        del words[index:index + 2]
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn, tags=tags)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def remove_book_command(args, out):
    book = models.find_book(as_number(args[0])) if args else None
    if book is None:
        print("no such book", file=out)
        return 1
    try:
        models.remove_book(book)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("removed book %d" % book.id, file=out)


def rename_book_command(args, out):
    book = models.find_book(as_number(args[0])) if args else None
    if book is None:
        print("no such book", file=out)
        return 1
    try:
        models.change_book(book, {"title": " ".join(args[1:])})
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("renamed book %d" % book.id, file=out)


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
        position = args.index("--email")
        email = args[position + 1] if position + 1 < len(args) else None
        args[position:position + 2] = []
    try:
        member = models.add_member(" ".join(args), email)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


def number_or_text(word):
    """The number a word holds, or the word itself when it is not a whole number."""
    try:
        return int(word)
    except ValueError:
        return word


def rate_command(args, out):
    if len(args) != 2:
        print("usage: rate BOOK_ID STARS", file=out)
        return 2
    book_id, stars = [number_or_text(word) for word in args]
    try:
        book = models.rate_book(book_id, stars)
    except (models.NotFound, ValueError) as err:
        print(str(err), file=out)
        return 1
    rating, _ = models.rating_of(book)
    print("book %d rated %.1f" % (book.id, rating), file=out)


def top_command(args, out):
    books = models.top_books()
    if not books:
        print("no rated books", file=out)
        return
    print_books(books, out)


def email_command(args, out):
    if len(args) < 2:
        print("no such member", file=out)
        return 1
    try:
        member = models.find_member(int(args[0]))
        if member is None:
            print("no such member", file=out)
            return 1
        models.set_member_email(member, args[1])
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("member %d has email %s" % (member.id, member.email), file=out)


def find_member_arg(args):
    """The member whose id is the first argument, or None."""
    try:
        return models.find_member(int(args[0]))
    except (IndexError, ValueError):
        return None


def set_suspended_command(args, out, suspended):
    member = find_member_arg(args)
    if member is None:
        print("no such member", file=out)
        return 1
    member.suspended = suspended
    if suspended:
        print("member %d suspended" % member.id, file=out)
    else:
        print("member %d can borrow again" % member.id, file=out)


def suspend_command(args, out):
    if not args:
        print("usage: suspend ID", file=out)
        return 2
    return set_suspended_command(args, out, True)


def unsuspend_command(args, out):
    if not args:
        print("usage: unsuspend ID", file=out)
        return 2
    return set_suspended_command(args, out, False)


def suspended_command(args, out):
    for member in sorted(models.MEMBERS, key=lambda m: m.id):
        if member.suspended:
            print("%d  %s" % (member.id, member.name), file=out)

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
    for loan in late:
        print("book %d  member %d  due %s  %d days late" % (
            loan.book_id, loan.member_id, loan.due.isoformat(), (on - loan.due).days,
        ), file=out)


def renew_command(args, out):
    if not args:
        print("book id is needed", file=out)
        return 1
    try:
        book_id = int(args[0])
    except ValueError:
        print("book id must be a number", file=out)
        return 1
    try:
        loan = models.renew(book_id)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("due %s" % loan.due.isoformat(), file=out)


def fines_command(args, out):
    members = models.fines()
    if not members:
        print("no fines", file=out)
        return 0
    for member in members:
        print("%d  %s  %d" % (member.id, member.name, member.owes), file=out)


def pay_command(args, out):
    if len(args) < 2:
        print("member id and amount are needed", file=out)
        return 1
    try:
        member_id = int(args[0])
    except ValueError:
        print("no such member", file=out)
        return 1
    try:
        amount = int(args[1])
    except ValueError:
        print("amount must be a whole number above 0", file=out)
        return 1
    try:
        member = models.pay(member_id, amount)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("member %d owes %d" % (member.id, member.owes), file=out)


def as_number(text):
    """The number that text spells, or None."""
    try:
        return int(text)
    except ValueError:
        return None


def holds_command(args, out):
    if not args:
        print("usage: holds BOOK_ID", file=out)
        return 2
    book = models.find_book(as_number(args[0]))
    if book is None:
        print("no such book", file=out)
        return 1
    queue = models.holds_of(book.id)
    if not queue:
        print("no holds", file=out)
        return 0
    for position, hold in enumerate(queue, start=1):
        print("%d  member %d" % (position, hold.member_id), file=out)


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


def hold_command(args, out):
    if len(args) < 2:
        print("usage: hold BOOK_ID MEMBER_ID", file=out)
        return 2
    try:
        hold = models.place_hold(as_number(args[0]), as_number(args[1]))
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    print("hold %d" % models.hold_position(hold.book_id, hold.member_id), file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command,
              "list the books: books [--sort title|author] [--available] [--tag WORD]"),
    "history": (history_command, "list a member's loans, latest first: history MEMBER_ID"),
    "stats": (stats_command, "count the books, members, loans and returns: stats"),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and their number of books"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "tags": (tags_command, "list the tags and how many books have each"),
    "add-book": (
        add_book_command,
        "add a book: add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]...",
    ),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "remove-book": (remove_book_command, "take a book off the shelf: remove-book ID"),
    "rename-book": (rename_book_command, "change a book's title: rename-book ID TITLE..."),
    "add-member": (add_member_command, "add a member: add-member NAME [--email ADDRESS]"),
    "email": (email_command, "set a member email: email MEMBER_ID ADDRESS"),
    "rate": (rate_command, "rate a book from 1 to 5 stars: rate BOOK_ID STARS"),
    "top": (top_command, "list the top rated books"),
    "suspend": (suspend_command, "suspend a member so they cannot borrow: suspend ID"),
    "unsuspend": (unsuspend_command, "let a suspended member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE], DATE is YYYY-MM-DD, default today"),
    "renew": (renew_command, "renew a loan for another loan period: renew BOOK_ID"),
    "reference": (reference_command, "keep a book in the library: reference ID"),
    "unreference": (unreference_command, "make a book lendable: unreference ID"),
    "references": (references_command, "list the reference books"),
    "fines": (fines_command, "list the members who owe money, the most first"),
    "pay": (pay_command, "pay part of a fine: pay MEMBER_ID AMOUNT, AMOUNT in cents"),
    "holds": (holds_command, "list the holds on a book, the next first: holds BOOK_ID"),
    "hold": (hold_command, "wait for a book that is out: hold BOOK_ID MEMBER_ID"),
    "log": (log_command, "show the log, the newest first: log [books|members|loans]"),
    "clear-log": (clear_log_command, "empty the log: clear-log"),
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
