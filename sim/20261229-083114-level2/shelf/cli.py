"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models


def split_tag_options(args):
    """Split the arguments into the words and the values of the --tag options.

    A --tag with no value after it gives the value "".
    """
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


def book_line(book):
    line = "%d  %s, by %s" % (book.id, book.title, book.author)
    if book.tags:
        line += " [%s]" % ", ".join(book.tags)
    return line


def print_books(books, out):
    for book in books:
        print(book_line(book), file=out)


def books_command(args, out):
    _, tags = split_tag_options(args)
    if not tags:
        books = list(models.BOOKS)
    elif len(tags) == 1 and tags[0]:
        books = models.books_with_tag(tags[0])
    else:
        print("usage: books [--tag WORD]", file=out)
        return 2
    print_books(books, out)


def members_command(args, out):
    for member in models.MEMBERS:
        line = "%d  %s" % (member.id, member.name)
        print(line, file=out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def tags_command(args, out):
    for tag, count in models.tag_counts():
        print("%s  %d" % (tag, count), file=out)


def add_book_command(args, out):
    isbn = None
    rest = list(args)
    if "--isbn" in rest:
        index = rest.index("--isbn")
        isbn = rest[index + 1] if index + 1 < len(rest) else ""
        del rest[index:index + 2]
    words, tags = split_tag_options(rest)
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn, tags=tags)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def isbn_command(args, out):
    book = models.find_isbn(args[0] if args else "")
    if book is None:
        print("no such book", file=out)
        return 1
    print(book_line(book), file=out)


def add_member_command(args, out):
    try:
        member = models.add_member(" ".join(args))
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books; books --tag WORD lists those with that tag"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "tags": (tags_command, "list the tags and how many books have each"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]..."),
    "isbn": (isbn_command, "find a book by isbn: isbn NUMBER"),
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
