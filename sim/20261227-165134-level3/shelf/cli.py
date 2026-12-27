"""The command line: python3 -m shelf.cli <command>."""
import datetime

import sys

from shelf import config, models


def print_books(books, out):
    for book in books:
        line = "%d  %s, by %s" % (book.id, book.title, book.author)
        if book.tags:
            line += " [%s]" % ", ".join(book.tags)
        if models.rating(book.id) is not None:
            line += " *%.1f" % models.rating(book.id)
        if book.reference:
            line += " (reference)"
        if models.find_loan(book.id) is not None:
            line += " (out)"
        if book.damage:
            line += " (damaged)"
        print(line, file=out)


def books_command(args, out):
    books = list(models.BOOKS)
    if "--tag" in args:
        wanted = args[args.index("--tag") + 1].lower()
        books = [b for b in books if wanted in b.tags]
    if "--available" in args:
        books = [b for b in books if models.find_loan(b.id) is None]
    if "--sort" in args:
        key = args[args.index("--sort") + 1]
        if key not in ("title", "author"):
            print("sort must be title or author", file=out)
            return 1
        books = models.sort_books(books, key)
    print_books(books, out)


def tags_command(args, out):
    for tag, number in models.tag_counts():
        print("%s  %d" % (tag, number), file=out)


def remove_book_command(args, out):
    try:
        book = models.remove_book(int(args[0]) if args and args[0].isdigit() else None)
    except (LookupError, ValueError) as err:
        print(err.args[0], file=out)
        return 1
    print("removed book %d" % book.id, file=out)


def rename_book_command(args, out):
    book = models.find_book(int(args[0]) if args and args[0].isdigit() else None)
    if book is None:
        print("no such book", file=out)
        return 1
    try:
        models.edit_book(book, {"title": " ".join(args[1:])})
    except ValueError as err:
        print(err, file=out)
        return 1
    print("renamed book %d" % book.id, file=out)


def members_command(args, out):
    for member in models.MEMBERS:
        line = "%d  %s" % (member.id, member.name)
        if member.owes:
            line += " owes %d" % member.owes
        if member.suspended:
            line += " (suspended)"
        if member.email:
            line += " <%s>" % member.email
        print(line, file=out)


def set_suspended(args, out, suspended, said):
    member = models.find_member(int(args[0]) if args and args[0].isdigit() else None)
    if member is None:
        print("no such member", file=out)
        return 1
    member.suspended = suspended
    print(said % member.id, file=out)


def suspend_command(args, out):
    return set_suspended(args, out, True, "member %d suspended")


def unsuspend_command(args, out):
    return set_suspended(args, out, False, "member %d can borrow again")


def suspended_command(args, out):
    for member in models.MEMBERS:
        if member.suspended:
            print("%d  %s" % (member.id, member.name), file=out)


def holds_command(args, out):
    book_id = int(args[0]) if args and args[0].isdigit() else None
    if models.find_book(book_id) is None:
        print("no such book", file=out)
        return 1
    for position, member_id in enumerate(models.holders(book_id), 1):
        print("%d  member %d" % (position, member_id), file=out)
    if not models.holders(book_id):
        print("no holds", file=out)


def hold_command(args, out):
    ids = [int(a) if a.isdigit() else None for a in (list(args) + ["", ""])[:2]]
    try:
        position = models.place_hold(*ids)
    except (LookupError, ValueError) as err:
        print(err.args[0], file=out)
        return 1
    print("hold %d" % position, file=out)


def loans_command(args, out):
    for loan in models.LOANS:
        print("book %d is out to member %d" % (loan.book_id, loan.member_id), file=out)


def overdue_command(args, out):
    try:
        day = datetime.date.fromisoformat(args[0]) if args else datetime.date.today()
    except ValueError:
        print("on must be a date, YYYY-MM-DD", file=out)
        return 1
    late = models.overdue(day)
    for loan in late:
        print("book %d  member %d  due %s  %d days late"
              % (loan.book_id, loan.member_id, loan.due.isoformat(), (day - loan.due).days), file=out)
    if not late:
        print("nothing is overdue", file=out)


def renew_command(args, out):
    loan = models.find_loan(int(args[0]) if args and args[0].isdigit() else None)
    if loan is None:
        print("the book is not out", file=out)
        return 1
    if loan.renewals >= config.MAX_RENEWALS:
        print("no renewals left", file=out)
        return 1
    loan.renewals += 1
    loan.due += datetime.timedelta(days=config.LOAN_DAYS)
    print("due %s" % loan.due.isoformat(), file=out)


def history_command(args, out):
    if not args or not args[0].isdigit() or models.find_member(int(args[0])) is None:
        print("no such member", file=out)
        return 1
    for loan, back in models.history(member_id=int(args[0])):
        state = "returned %s" % back.isoformat() if back else "still out"
        print("%s  book %d  %s" % (loan.lent.isoformat(), loan.book_id, state), file=out)


def stats_command(args, out):
    s = models.stats()
    print("books %d  members %d  loans %d  returns %d"
          % (s["books"], s["members"], s["loans"], s["returns"]), file=out)


def add_book_command(args, out):
    words, tags = list(args), []
    while "--tag" in words:
        at = words.index("--tag")
        tags.append(words[at + 1])
        del words[at:at + 2]
    args, isbn = list(args), None
    if "--isbn" in args:
        at = args.index("--isbn")
        isbn = args[at + 1]
        del args[at:at + 2]
    if isbn is not None:
        try:
            isbn = models.clean_isbn(isbn)
        except ValueError as err:
            print("not added: %s" % err, file=out)
            return 1
    words = list(args)
    title, author = (words + ["", ""])[:2]
    try:
        book = models.add_book(title, author, tags)
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    book.isbn = isbn
    print("added book %d" % book.id, file=out)


def search_command(args, out):
    found = models.search_books(models.BOOKS, " ".join(args))
    print_books(found, out)
    if not found:
        print("no books found", file=out)


def authors_command(args, out):
    for author, number in models.author_counts():
        print("%s  %d" % (author, number), file=out)


def add_member_command(args, out):
    args, email = list(args), None
    if "--email" in args:
        at = args.index("--email")
        email = args[at + 1]
        del args[at:at + 2]
    if email is not None:
        try:
            email = models.clean_email(email)
        except ValueError as err:
            print("not added: %s" % err, file=out)
            return 1
    try:
        member = models.add_member(" ".join(args))
    except ValueError as err:
        print("not added: %s" % err, file=out)
        return 1
    member.email = email
    print("added member %d" % member.id, file=out)


def email_command(args, out):
    who = models.find_member(int(args[0]) if args and args[0].isdigit() else None)
    if who is None:
        print("no such member", file=out)
        return 1
    try:
        who.email = models.clean_email(args[1] if len(args) > 1 else None, who)
    except ValueError as err:
        print(err, file=out)
        return 1
    print("member %d has email %s" % (who.id, who.email), file=out)
def rate_command(args, out):
    book_id, stars = [int(a) if a.isdigit() else None for a in (list(args) + ["", ""])[:2]]
    try:
        models.rate(book_id, stars)
    except (LookupError, ValueError) as err:
        print(err.args[0], file=out)
        return 1
    print("book %d rated %.1f" % (book_id, models.rating(book_id)), file=out)


def top_command(args, out):
    print_books(models.top_books(), out)
    if not models.top_books():
        print("no rated books", file=out)
def isbn_command(args, out):
    book = models.find_isbn(models.plain_isbn(" ".join(args)))
    if book is None:
        print("no such book", file=out)
        return 1
    print_books([book], out)
def damaged_command(args, out):
    print_books(models.damaged_books(), out)
    if not models.damaged_books():
        print("no damaged books", file=out)


def repair_command(args, out):
    try:
        book = models.repair(int(args[0]) if args and args[0].isdigit() else None)
    except (LookupError, ValueError) as err:
        print(err.args[0], file=out)
        return 1
    print("repaired book %d" % book.id, file=out)
def change_reference(args, out, reference, said):
    try:
        book = models.set_reference(int(args[0]) if args and args[0].isdigit() else None, reference)
    except (LookupError, ValueError) as err:
        print(err.args[0], file=out)
        return 1
    print(said % book.id, file=out)


def reference_command(args, out):
    return change_reference(args, out, True, "book %d stays in the library")


def unreference_command(args, out):
    return change_reference(args, out, False, "book %d can be lent")


def references_command(args, out):
    found = [b for b in models.BOOKS if b.reference]
    print_books(found, out)
    if not found:
        print("no reference books", file=out)
def fines_command(args, out):
    for member in models.debtors():
        print("%d  %s  %d" % (member.id, member.name, member.owes), file=out)
    if not models.debtors():
        print("no fines", file=out)


def pay_command(args, out):
    member = models.find_member(int(args[0]) if args and args[0].isdigit() else None)
    if member is None:
        print("no such member", file=out)
        return 1
    try:
        models.pay(member, int(args[1]) if len(args) > 1 and args[1].isdigit() else None)
    except ValueError as err:
        print(err, file=out)
        return 1
    print("member %d owes %d" % (member.id, member.owes), file=out)
def log_command(args, out):
    try:
        entries = models.log_entries(args[0] if args else None)
    except ValueError as err:
        print(err, file=out)
        return 1
    for number, what in entries:
        print("%d  %s" % (number, what), file=out)
    if not entries:
        print("the log is empty", file=out)


def clear_log_command(args, out):
    print("cleared %d entries" % len(models.LOG), file=out)
    models.LOG.clear()


# The command table: name -> (function, help).
COMMANDS = {
    "books": (books_command, "list the books"),
    "members": (members_command, "list the members"),
    "loans": (loans_command, "list the books that are out"),
    "add-book": (add_book_command, "add a book: add-book TITLE AUTHOR"),
    "add-member": (add_member_command, "add a member: add-member NAME"),
    "suspend": (suspend_command, "suspend a member: suspend ID"),
    "unsuspend": (unsuspend_command, "end a suspension: unsuspend ID"),
    "suspended": (suspended_command, "list the suspended members"),
    "email": (email_command, "set a member's address: email MEMBER_ID ADDRESS"),
    "tags": (tags_command, "list the tags"),
    "rate": (rate_command, "rate a book: rate BOOK_ID STARS"),
    "top": (top_command, "list the best rated books"),
    "isbn": (isbn_command, "find a book by its ISBN: isbn NUMBER"),
    "overdue": (overdue_command, "list the late loans: overdue [DATE]"),
    "renew": (renew_command, "give a loan more time: renew BOOK_ID"),
    "reference": (reference_command, "keep a book in the library: reference ID"),
    "unreference": (unreference_command, "allow a book to be lent: unreference ID"),
    "references": (references_command, "list the books that stay in the library"),
    "search": (search_command, "find books: search WORDS"),
    "authors": (authors_command, "list the authors"),
    "log": (log_command, "what happened: log [books|members|loans]"),
    "clear-log": (clear_log_command, "empty the log"),
    "damaged": (damaged_command, "list the damaged books"),
    "repair": (repair_command, "mark a book as repaired: repair ID"),
    "holds": (holds_command, "list who waits: holds BOOK_ID"),
    "hold": (hold_command, "wait for a book: hold BOOK_ID MEMBER_ID"),
    "fines": (fines_command, "list who owes fines"),
    "pay": (pay_command, "pay a fine: pay MEMBER_ID AMOUNT"),
    "remove-book": (remove_book_command, "remove a book: remove-book ID"),
    "rename-book": (rename_book_command, "rename a book: rename-book ID TITLE"),
    "history": (history_command, "what a member had: history MEMBER_ID"),
    "stats": (stats_command, "count the library"),
    "fines": (fines_command, "list who owes fines"),
    "pay": (pay_command, "pay a fine: pay MEMBER_ID AMOUNT"),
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
