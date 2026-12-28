"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import config, models, routes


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


def split_tag_options(args):
    """Split args into the plain words and the values of the --tag options."""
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
        if book.reference:
            line += " (reference)"
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
        print(line, file=out)


def books_command(args, out):
    sort, available, tag = None, None, None
    args = list(args)
    while args:
        word = args.pop(0)
        if word == "--sort":
            sort = args.pop(0) if args else ""
        elif word.startswith("--sort="):
            sort = word[len("--sort="):]
        elif word == "--available":
            available = True
        elif word == "--tag":
            tag = args.pop(0) if args else ""
        else:
            print("unknown option: %s" % word, file=out)
            return 2
    if sort is not None and sort not in ("title", "author"):
        print("sort must be title or author", file=out)
        return 1
    books = models.select_books(sort=sort, available=available)
    if tag is not None:
        tagged = {b.id for b in models.books_with_tag(tag)}
        books = [b for b in books if b.id in tagged]
    print_books(books, out)


def search_command(args, out):
    books = models.select_books(text=" ".join(args))
    if not books:
        print("no books found", file=out)
        return 0
    print_books(books, out)


def references_command(args, out):
    books = [book for book in models.BOOKS if book.reference]
    if not books:
        print("no reference books", file=out)
    else:
        print_books(books, out)


def authors_command(args, out):
    for name, count in models.authors():
        print("%s  %d" % (name, count), file=out)


def tag_books_command(args, out):
    _, tags = split_tag_options(args)
    if tags:
        books = models.books_with_tag(tags[0])
    else:
        books = list(models.BOOKS)
    print_books(books, out)


def tags_command(args, out):
    for tag, count in models.tag_counts():
        print("%s  %d" % (tag, count), file=out)


def members_command(args, out):
    for member in models.MEMBERS:
        line = "%d  %s" % (member.id, member.name)
        if member.email:
            line += " <%s>" % member.email
        if models.is_suspended(member.id):
            line += " (suspended)"
        if models.owed(member.id):
            line += " owes %d" % models.owed(member.id)
        print(line, file=out)


def fines_command(args, out):
    owing = models.fines()
    if not owing:
        print("no fines", file=out)
        return 0
    for member, owes in owing:
        print("%d  %s  %d" % (member.id, member.name, owes), file=out)


def whole_or_text(text):
    """The number that text spells, or the text itself when it is not a whole number."""
    try:
        return int(text)
    except ValueError:
        return text


def pay_command(args, out):
    if len(args) < 2:
        print("usage: pay MEMBER_ID AMOUNT", file=out)
        return 1
    body = {"member_id": whole_or_text(args[0]), "amount": whole_or_text(args[1])}
    status, data = routes.create_payment(body, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("member %d owes %d" % (data["id"], data["owes"]), file=out)


def suspended_command(args, out):
    for member in models.MEMBERS:
        if models.is_suspended(member.id):
            print("%d  %s" % (member.id, member.name), file=out)


def set_suspended_command(args, suspended, out):
    if not args:
        print("id is needed", file=out)
        return 1
    try:
        member_id = int(args[0])
    except ValueError:
        member_id = None
    member = models.set_suspended(member_id, suspended)
    if member is None:
        print("no such member", file=out)
        return 1
    if suspended:
        print("member %d suspended" % member.id, file=out)
    else:
        print("member %d can borrow again" % member.id, file=out)


def suspend_command(args, out):
    return set_suspended_command(args, True, out)


def unsuspend_command(args, out):
    return set_suspended_command(args, False, out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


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
        print("book %d  member %d  due %s  %d days late"
              % (loan.book_id, loan.member_id, loan.due.isoformat(), (on - loan.due).days),
              file=out)


def renew_command(args, out):
    try:
        book_id = int(args[0])
    except (IndexError, ValueError):
        print("book id must be a number", file=out)
        return 1
    if models.find_loan(book_id) is None:
        print("the book is not out", file=out)
        return 1
    try:
        loan = models.renew(book_id)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("due %s" % loan.due.isoformat(), file=out)


def history_command(args, out):
    try:
        member_id = int(args[0])
    except (IndexError, ValueError):
        print("no such member", file=out)
        return 1
    if models.find_member(member_id) is None:
        print("no such member", file=out)
        return 1
    for loan in reversed(models.HISTORY):
        if loan.member_id != member_id:
            continue
        ending = ("returned %s" % loan.returned.isoformat()
                  if loan.returned else "still out")
        print("%s  book %d  %s" % (loan.lent.isoformat(), loan.book_id, ending),
              file=out)


def stats_command(args, out):
    print("books %d  members %d  loans %d  returns %d" %
          (len(models.BOOKS), len(models.MEMBERS), len(models.LOANS),
           sum(loan.returned is not None for loan in models.HISTORY)), file=out)


def add_book_command(args, out):
    words, tags = split_tag_options(args)
    isbn = None
    if "--isbn" in words:
        index = words.index("--isbn")
        isbn = words[index + 1] if index + 1 < len(words) else ""
        del words[index:index + 2]
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn, tags)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def rate_command(args, out):
    if len(args) != 2:
        print("usage: rate BOOK_ID STARS", file=out)
        return 1
    try:
        book = models.add_rating(args[0], int(args[1]))
    except (ValueError, LookupError) as err:
        print(str(err), file=out)
        return 1
    print("book %d rated %.1f" % (book.id, models.rating_of(book.id)[0]), file=out)


def top_command(args, out):
    rated = [b for b in models.BOOKS if models.rating_of(b.id)[0] is not None]
    rated.sort(key=lambda b: (-models.rating_of(b.id)[0], b.id))
    books = rated[:config.TOP_COUNT]
    if not books:
        print("no rated books", file=out)
        return 0
    print_books(books, out)


def isbn_command(args, out):
    book = models.find_isbn(args[0] if args else None)
    if book is None:
        print("no such book", file=out)
        return 1
    print_books([book], out)


def to_int(text):
    """The text as an int, or None when it is not a number."""
    return routes.to_int(text) if text is not None else None


def remove_book_command(args, out):
    if not args:
        print("id is needed", file=out)
        return 1
    book_id = to_int(args[0])
    try:
        models.remove_book(book_id)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("removed book %d" % book_id, file=out)


def rename_book_command(args, out):
    if not args:
        print("id is needed", file=out)
        return 1
    book_id = to_int(args[0])
    try:
        models.change_book(book_id, {"title": " ".join(args[1:])})
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("renamed book %d" % book_id, file=out)


def holds_command(args, out):
    if not args:
        print("book id is needed", file=out)
        return 1
    book_id = to_int(args[0])
    if models.find_book(book_id) is None:
        print("no such book", file=out)
        return 1
    holds = models.holds_on(book_id)
    if not holds:
        print("no holds", file=out)
        return 0
    for hold in holds:
        print("%d  member %d" % (models.hold_position(hold), hold.member_id), file=out)


def hold_command(args, out):
    book_id = to_int(args[0]) if len(args) > 0 else None
    member_id = to_int(args[1]) if len(args) > 1 else None
    status, data = routes.create_hold({"book_id": book_id, "member_id": member_id}, {})
    if status != 201:
        print(data["error"], file=out)
        return 1
    print("hold %d" % data["position"], file=out)


def add_member_command(args, out):
    try:
        member = models.add_member(" ".join(args))
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


def reference_command(args, out):
    if not args:
        print("id is needed", file=out)
        return 1
    try:
        book_id = int(args[0])
    except ValueError:
        print("no such book", file=out)
        return 1
    try:
        models.set_reference(book_id, True)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("book %d stays in the library" % book_id, file=out)


def unreference_command(args, out):
    if not args:
        print("id is needed", file=out)
        return 1
    try:
        book_id = int(args[0])
    except ValueError:
        print("no such book", file=out)
        return 1
    try:
        models.set_reference(book_id, False)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print("book %d can be lent" % book_id, file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "log": (log_command, "show the log, newest first: log [books|members|loans]"),
    "clear-log": (clear_log_command, "empty the log"),
    "books": (books_command,
              "list the books: books [--sort title|author] [--available] [--tag WORD]"),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and their number of books"),
    "references": (references_command, "list the reference books"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE]"),
    "renew": (renew_command, "move a loan's due day later: renew BOOK_ID"),
    "history": (history_command, "list a member's loan history: history MEMBER_ID"),
    "stats": (stats_command, "show library loan statistics"),
    "add-book": (add_book_command,
                 "add a book: add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD ...]"),
    "tags": (tags_command, "list the tags with the number of books that have each"),
    "tag-books": (tag_books_command, "list the books with a tag: tag-books --tag WORD"),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "rate": (rate_command, "rate a book from 1 to 5 stars: rate BOOK_ID STARS"),
    "top": (top_command, "list the top rated books"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "reference": (reference_command, "make a book reference: reference ID"),
    "unreference": (unreference_command, "make a book lendable: unreference ID"),
    "remove-book": (remove_book_command, "remove a book that is not out: remove-book ID"),
    "rename-book": (rename_book_command, "change a book's title: rename-book ID TITLE..."),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a suspended member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "fines": (fines_command, "list the members who owe money, the most first"),
    "pay": (pay_command, "pay off part of what a member owes: pay MEMBER_ID AMOUNT"),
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
