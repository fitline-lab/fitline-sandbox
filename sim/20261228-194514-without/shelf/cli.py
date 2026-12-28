"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import models


def split_tags(args):
    """Split the --tag WORD options from the other words. Return (words, tags).

    Raise ValueError when a --tag has no word after it.
    """
    words, tags = [], []
    rest = iter(args)
    for arg in rest:
        if arg == "--tag":
            word = next(rest, None)
            if word is None:
                raise ValueError("--tag needs a word")
            tags.append(word)
        else:
            words.append(arg)
    return words, tags


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
        print(line, file=out)


def books_command(args, out):
    try:
        _, tags = split_tags(args)
    except ValueError as err:
        print("not listed: %s" % err, file=out)
        return 2
    if len(tags) > 1:
        print("not listed: give one --tag WORD", file=out)
        return 2
    if tags:
        books = models.find_books_by_tag(tags[0])
    else:
        books = list(models.BOOKS)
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
    try:
        words, tags = split_tags(args)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    isbn = None
    if "--isbn" in words:
        position = words.index("--isbn")
        isbn = words[position + 1] if position + 1 < len(words) else ""
        del words[position:position + 2]
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn, tags)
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
    "tags": (tags_command, "list the tags with the number of books: tags"),
    "add-book": (add_book_command,
                 "add a book: add-book TITLE AUTHOR [--isbn NUMBER] [--tag WORD]..."),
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
