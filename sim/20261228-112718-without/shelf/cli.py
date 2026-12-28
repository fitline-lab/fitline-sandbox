"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models, routes


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        if models.is_out(book.id):
            line += " (out)"
        print(line, file=out)


def books_command(args, out):
    sort, available = None, None
    i = 0
    while i < len(args):
        if args[i] == "--sort":
            sort = args[i + 1] if i + 1 < len(args) else ""
            i += 2
        elif args[i] == "--available":
            available = True
            i += 1
        else:
            print("unknown option: %s" % args[i], file=out)
            return 1
    try:
        books = models.select_books(sort=sort, available=available)
    except ValueError as err:
        print(str(err), file=out)
        return 1
    print_books(books, out)


def search_command(args, out):
    books = models.select_books(" ".join(args))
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
        print(line, file=out)


def suspended_command(args, out):
    for member in sorted(models.MEMBERS, key=lambda m: m.id):
        if member.suspended:
            print("%d  %s" % (member.id, member.name), file=out)


def set_suspended(args, suspended, out):
    """Suspend or unsuspend the member named by the first argument."""
    try:
        member = models.find_member(int(args[0]))
    except (IndexError, ValueError):
        member = None
    if member is None:
        print("no such member", file=out)
        return 1
    models.set_suspended(member, suspended)
    if suspended:
        print("member %d suspended" % member.id, file=out)
    else:
        print("member %d can borrow again" % member.id, file=out)


def suspend_command(args, out):
    return set_suspended(args, True, out)


def unsuspend_command(args, out):
    return set_suspended(args, False, out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def add_book_command(args, out):
    words = list(args)
    isbn = None
    if "--isbn" in words:
        i = words.index("--isbn")
        isbn = words[i + 1] if i + 1 < len(words) else ""
        del words[i:i + 2]
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn)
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


def _number(args, i):
    """The argument at i as a number, or None when it is missing or not one."""
    try:
        return int(args[i])
    except (IndexError, ValueError):
        return None


def holds_command(args, out):
    book = models.find_book(_number(args, 0))
    if book is None:
        print("no such book", file=out)
        return 1
    queue = models.holds_for(book.id)
    if not queue:
        print("no holds", file=out)
    for position, hold in enumerate(queue, 1):
        print("%d  member %d" % (position, hold.member_id), file=out)


def hold_command(args, out):
    body = {"book_id": _number(args, 0), "member_id": _number(args, 1)}
    status, data = routes.create_hold(body, {})
    if status != 201:
        print(data["error"], file=out)
        return 1
    print("hold %d" % data["position"], file=out)


def add_member_command(args, out):
    words = list(args)
    email = None
    if "--email" in words:
        index = words.index("--email")
        email = words[index + 1] if index + 1 < len(words) else ""
        del words[index:index + 2]
    try:
        member = models.add_member(" ".join(words), email)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


def email_command(args, out):
    member_id = int(args[0]) if args else None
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


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books: books [--sort title|author] [--available]"),
    "search": (search_command, "find the books whose title or author has WORDS: search WORDS..."),
    "authors": (authors_command, "list the authors and their number of books"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER]"),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME [--email ADDRESS]"),
    "email": (email_command, "set a member email: email MEMBER_ID ADDRESS"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a suspended member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "holds": (holds_command, "list the holds on a book: holds BOOK_ID"),
    "hold": (hold_command, "hold a book for a member: hold BOOK_ID MEMBER_ID"),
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
