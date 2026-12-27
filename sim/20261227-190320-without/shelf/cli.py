"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import config, models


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
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
        print(line, file=out)


def books_command(args, out):
    _, tags = split_tags(args)
    books = models.books_tagged(tags[0]) if tags else list(models.BOOKS)
    print_books(books, out)


def tags_command(args, out):
    for tag, count in models.tag_counts():
        print("%s  %d" % (tag, count), file=out)


def members_command(args, out):
    for member in models.MEMBERS:
        line = "%d  %s" % (member.id, member.name)
        print(line, file=out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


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


def isbn_command(args, out):
    book = models.find_isbn(" ".join(args))
    if book is None:
        print("no such book", file=out)
        return 1
    print_books([book], out)


def add_member_command(args, out):
    try:
        member = models.add_member(" ".join(args))
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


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


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books, or those with a tag: books [--tag WORD]"),
    "tags": (tags_command, "list the tags and how many books have each: tags"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]..."),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "overdue": (overdue_command, "list the overdue loans: overdue [DATE]"),
    "renew": (renew_command, "renew a loan: renew BOOK_ID"),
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
