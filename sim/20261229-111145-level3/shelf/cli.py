"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models, routes


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        if models.is_out(book.id):
            line += " (out)"
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
        rating, _ = models.rating_of(book.id)
        if rating is not None:
            line += " *%.1f" % rating
        print(line, file=out)


def books_command(args, out):
    sort, available = None, None
    args = list(args)
    while args:
        word = args.pop(0)
        if word == "--available":
            available = "yes"
        elif word == "--sort":
            sort = args.pop(0) if args else ""
        else:
            print("unknown option: %s" % word, file=out)
            return 2
    try:
        books = models.search_books(None, sort, available)
    except ValueError as err:
        print(err, file=out)
        return 1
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
        if member.suspended:
            line += " (suspended)"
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


def overdue_command(args, out):
    query = {"on": args[0]} if args else {}
    status, data = routes.list_overdue({}, query)
    if status != 200:
        print(data["error"], file=out)
        return 1
    if not data:
        print("nothing is overdue", file=out)
    for loan in data:
        print("book %d  member %d  due %s  %d days late" % (loan["book_id"], loan["member_id"], loan["due"], loan["days_late"]), file=out)


def renew_command(args, out):
    if len(args) != 1:
        print("usage: renew BOOK_ID", file=out)
        return 2
    status, data = routes.create_renewal({"book_id": whole_or_text(args[0])}, {})
    if status != 200:
        print(data["error"], file=out)
        return 1
    print("due %s" % data["due"], file=out)


def add_book_command(args, out):
    words = list(args)
    isbn = None
    tags = []
    while "--tag" in words:
        i = words.index("--tag")
        if i + 1 >= len(words):
            print("not added: tags must be a list of words", file=out)
            return 1
        tags.append(words[i + 1])
        del words[i:i + 2]
    if "--isbn" in words:
        i = words.index("--isbn")
        isbn = words[i + 1] if i + 1 < len(words) else ""
        del words[i:i + 2]
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn, tags)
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


def tags_command(args, out):
    for tag, count in models.tag_counts():
        print("%s  %d" % (tag, count), file=out)


def add_member_command(args, out):
    try:
        member = models.add_member(" ".join(args))
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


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


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books: books [--sort title|author] [--available] [--tag WORD]"),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and their number of books"),
    "rate": (rate_command, "rate a book from 1 to 5 stars: rate BOOK_ID STARS"),
    "top": (top_command, "list the best rated books"),
    "members": (members_command, "list the members"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a suspended member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "loans": (loans_command, "list the books that are out"),
    "renew": (renew_command, "renew a loan: renew BOOK_ID"),
    "overdue": (overdue_command, "list overdue loans: overdue [YYYY-MM-DD]"),
    "holds": (lambda args, out: 0, "list holds: holds BOOK_ID"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER]"),
    "tags": (tags_command, "list tags and their counts"),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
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
