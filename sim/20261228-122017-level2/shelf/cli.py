"""The command line: python3 -m shelf.cli <command>."""

import sys

from shelf import config, models


SORTS = ("title", "author")


def add_book_annotations(book, line):
    if book.damage is not None:
        line += " (damaged)"
    return line


def add_rating_annotation(book, line):
    """Leave rating output in a separate annotation hook for merge safety."""
    if hasattr(models, "book_rating"):
        rating = models.book_rating(book)
        if rating is not None:
            line += " *%.1f" % rating
    return line


# Rating display can be added independently without touching print_books.


def render_book_line(book):
    """Render the stable portion shared by all book line decorators."""
    book_id = book.id
    return "%d  %s, by %s" % (book_id, book.title, book.author)


def print_books(books, out):
    for book in books:
        print(annotate_book(book), file=out)


def annotate_book(book):
    line = render_book_line(book)
    line = annotate_book_line(book, line)
    return add_availability_annotation(book, line)


def annotate_book_line(book, line):
    return add_book_annotations(book, add_rating_annotation(book, line))


def add_availability_annotation(book, line):
    """Add availability without modifying the main print loop."""
    if models.is_out(book.id):
        line += " (out)"
    return line


# Reference and rating decorators can wrap this renderer independently.


def books_command(args, out):
    sort, available = None, None
    args = list(args)
    while args:
        option = args.pop(0)
        if option.startswith("--sort="):
            sort = option[len("--sort="):]
        elif option == "--sort":
            sort = args.pop(0) if args else ""
        elif option == "--available":
            available = True
            continue
        else:
            print("unknown option: %s" % option, file=out)
            return 1
        if sort not in SORTS:
            print("sort must be title or author", file=out)
            return 1
    print_books(models.search_books(models.BOOKS, None, sort, available), out)


def search_command(args, out):
    books = models.search_books(models.BOOKS, " ".join(args))
    if not books:
        print("no books found", file=out)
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
    return set_suspended_command(args, out, True)


def unsuspend_command(args, out):
    return set_suspended_command(args, out, False)


def suspended_command(args, out):
    for member in sorted(models.MEMBERS, key=lambda m: m.id):
        if member.suspended:
            print("%d  %s" % (member.id, member.name), file=out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def rate_command(args, out):
    if len(args) != 2:
        print("usage: rate BOOK_ID STARS", file=out)
        return 1
    book_id, stars = args
    try:
        book_id = int(book_id)
    except ValueError:
        pass  # no such book: the model says so below
    try:
        stars = int(stars)
    except ValueError:
        pass  # not a number: the model says so below
    try:
        models.rate_book(book_id, stars)
    except (LookupError, ValueError) as err:
        print(str(err), file=out)
        return 1
    book = models.find_book(book_id)
    print("book %d rated %.1f" % (book.id, models.book_rating(book)), file=out)


def top_command(args, out):
    best = models.top_books()
    if not best:
        print("no rated books", file=out)
        return 0
    print_books(best, out)


def add_book_command(args, out):
    words = list(args)
    isbn = None
    if "--isbn" in words:
        index = words.index("--isbn")
        isbn = words[index + 1] if index + 1 < len(words) else ""
        words = words[:index]
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, isbn)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added book %d" % book.id, file=out)


def isbn_command(args, out):
    book = models.find_book_by_isbn(args[0] if args else "")
    if book is None:
        print("no such book", file=out)
        return 1
    print_book_status(book, out)


def damaged_command(args, out):
    books = [book for book in models.BOOKS if book.damage is not None]
    if not books:
        print("no damaged books", file=out)
    else:
        print_books(books, out)


def repair_command(args, out):
    book = models.find_book(int(args[0]) if args else 0)
    if book is None:
        print("no such book", file=out)
        return 1
    if book.damage is None:
        print("the book is not damaged", file=out)
        return 1
    book.damage = None
    print("repaired book %d" % book.id, file=out)


def add_member_command(args, out):
    try:
        member = models.add_member(" ".join(args))
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    print("added member %d" % member.id, file=out)


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books: books [--sort title|author] [--available]"),
    "search": (search_command, "find books by title or author: search WORDS..."),
    "authors": (authors_command, "list the authors and their number of books"),
    "members": (members_command, "list the members"),
    "rate": (rate_command, "rate a book from 1 to %d stars: rate BOOK_ID STARS" % config.MAX_STARS),
    "top": (top_command, "list the best rated books"),
    "loans": (loans_command, "list the books that are out"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR [--isbn NUMBER]"),
    "isbn": (isbn_command, "find a book by ISBN: isbn NUMBER"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "damaged": (damaged_command, "list damaged books"),
    "repair": (repair_command, "repair a book: repair ID"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "let a member borrow again: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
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
