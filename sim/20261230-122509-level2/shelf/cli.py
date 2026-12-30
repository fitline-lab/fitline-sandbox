"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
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


def books_command(args, out):
    words, tags = split_tag_options(args)
    if words or tags is None or len(tags) > 1:
        print("usage: books [--tag WORD]", file=out)
        return 2
    books = models.books_with_tag(tags[0]) if tags else list(models.BOOKS)
    print_books(books, out)


def tags_command(args, out):
    for tag, number in models.tag_counts():
        print("%s  %d" % (tag, number), file=out)


def members_command(args, out):
    for member in models.MEMBERS:
        line = "%d  %s" % (member.id, member.name)
        print(line, file=out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def add_book_command(args, out):
    words, tags = split_tag_options(args)
    title, author = (words + ["", ""])[:2]
    try:
        if tags is None:
            raise ValueError("tags must be a list of words")
        book = models.add_book(title, author, tags)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def add_member_command(args, out):
    try:
        member = models.add_member(" ".join(args))
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books, or those with a tag: books [--tag WORD]"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "tags": (tags_command, "list the tags, each with the number of books that have it"),
    "add-book": (
        add_book_command,
        "add a book: add-book TITLE AUTHOR [--tag WORD ...]",
    ),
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
