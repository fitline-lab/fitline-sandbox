"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""
import datetime

from shelf import config, models


def book_json(book):
    return {
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "tags": list(book.tags),
        "rating": models.rating(book.id),
        "ratings": len(models.stars_of(book.id)),
        "isbn": book.isbn,
        "reference": book.reference,
        "available": models.find_loan(book.id) is None,
        "damage": book.damage,
    }


def member_json(member):
    return {
        "id": member.id,
        "name": member.name,
        "owes": member.owes,
        "suspended": member.suspended,
        "loans": models.loans_of(member.id),
        "email": member.email,
    }


def loan_json(loan):
    return {
        "book_id": loan.book_id,
        "member_id": loan.member_id,
        "lent": loan.lent.isoformat(),
        "due": loan.due.isoformat(),
        "renewals": loan.renewals,
    }


def list_log(body, query):
    try:
        entries = models.log_entries(query.get("kind"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, [{"number": number, "what": what} for number, what in entries]


def clear_log(body, query):
    cleared = len(models.LOG)
    models.LOG.clear()
    return 200, {"cleared": cleared}
BAD_DAY = "on must be a date, YYYY-MM-DD"


def parse_day(text):
    """The day text names, today when there is none, None when it is no date."""
    if text is None:
        return datetime.date.today()
    try:
        if len(text) != 10:
            return None
        return datetime.date.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def list_books(body, query):
    books = list(models.BOOKS)
    if "tag" in query:
        books = [b for b in books if query["tag"].lower() in b.tags]
    if "min_rating" in query:
        lowest = query["min_rating"]
        if not (lowest.isdigit() and 1 <= int(lowest) <= config.MAX_STARS):
            return 400, {"error": "min_rating must be a number from 1 to %d" % config.MAX_STARS}
        books = [b for b in books if (models.rating(b.id) or 0) >= int(lowest)]
    if query.get("reference", "yes") not in ("yes", "no"):
        return 400, {"error": "reference must be yes or no"}
    if "reference" in query:
        books = [b for b in books if b.reference == (query["reference"] == "yes")]
    size_text = query.get("per_page", str(config.PAGE_SIZE))
    if "per_page" in query and not (size_text.isdigit() and 1 <= int(size_text) <= config.MAX_PAGE_SIZE):
        return 400, {"error": "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE}
    if query.get("sort", "title") not in ("title", "author"):
        return 400, {"error": "sort must be title or author"}
    if query.get("available", "yes") not in ("yes", "no"):
        return 400, {"error": "available must be yes or no"}
    if "q" in query:
        books = models.search_books(books, query["q"])
    if "available" in query:
        books = [b for b in books if (models.find_loan(b.id) is None) == (query["available"] == "yes")]
    if "sort" in query:
        books = models.sort_books(books, query["sort"])
    page = max(int(query.get("page", "1")), 1)
    size = int(size_text)
    start = (page - 1) * size
    return 200, [book_json(b) for b in books[start:start + size]]


def list_tags(body, query):
    return 200, [{"tag": tag, "books": number} for tag, number in models.tag_counts()]
def mark_reference(body, query):
    body = body or {}
    if body.get("id") is None:
        return 400, {"error": "id is needed"}
    try:
        book = models.set_reference(body["id"], bool(body.get("reference", True)))
    except LookupError as err:
        return 404, {"error": err.args[0]}
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, book_json(book)


def rate_book(body, query):
    body = body or {}
    try:
        models.rate(body.get("id"), body.get("stars"))
    except LookupError as err:
        return 404, {"error": err.args[0]}
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(models.find_book(body["id"]))


def list_top(body, query):
    return 200, [book_json(b) for b in models.top_books()]


def create_book(body, query):
    body = body or {}
    isbn = (body or {}).get("isbn")
    if isbn is not None:
        try:
            isbn = models.clean_isbn(isbn)
        except ValueError as err:
            return 400, {"error": str(err)}
    try:
        book = models.add_book(body.get("title"), body.get("author"), body.get("tags"))
    except ValueError as err:
        return 400, {"error": str(err)}
    book.isbn = isbn
    return 201, book_json(book)


def suspend_member(body, query):
    body = body or {}
    if body.get("id") is None:
        return 400, {"error": "id is needed"}
    member = models.find_member(body["id"])
    if member is None:
        return 404, {"error": "no such member"}
    member.suspended = bool(body.get("suspended", True))
    return 200, member_json(member)
def show_isbn(body, query):
    book = models.find_isbn(models.plain_isbn(query.get("isbn", "")))
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def update_book(body, query):
    body = body or {}
    book = models.find_book(body.get("id"))
    if book is None:
        return 404, {"error": "no such book"}
    try:
        models.edit_book(book, body)
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(book)


def delete_book(body, query):
    try:
        book = models.remove_book((body or {}).get("id"))
    except LookupError as err:
        return 404, {"error": err.args[0]}
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, book_json(book)


def list_removed(body, query):
    return 200, [book_json(b) for b in models.REMOVED]


def list_members(body, query):
    members = list(models.MEMBERS)
    if query.get("suspended") == "yes":
        members = [m for m in members if m.suspended]
    if "email" in query:
        members = [m for m in members if m.email == query["email"].strip().lower()]
    return 200, [member_json(m) for m in members]


def list_authors(body, query):
    return 200, [{"author": author, "books": number} for author, number in models.author_counts()]


def create_member(body, query):
    body = body or {}
    email = (body or {}).get("email")
    if email is not None:
        try:
            email = models.clean_email(email)
        except ValueError as err:
            return 400, {"error": str(err)}
    try:
        member = models.add_member(body.get("name"))
    except ValueError as err:
        return 400, {"error": str(err)}
    member.email = email
    return 201, member_json(member)


def set_email(body, query):
    body = body or {}
    member = models.find_member(body.get("id"))
    if member is None:
        return 404, {"error": "no such member"}
    try:
        member.email = models.clean_email(body.get("email"), member)
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, member_json(member)
def renew_loan(body, query):
    body = body or {}
    loan = models.find_loan(body.get("book_id"))
    if loan is None:
        return 404, {"error": "the book is not out"}
    if loan.renewals >= config.MAX_RENEWALS:
        return 409, {"error": "no renewals left"}
    loan.renewals += 1
    loan.due += datetime.timedelta(days=config.LOAN_DAYS)
    return 200, loan_json(loan)


def list_overdue(body, query):
    day = parse_day(query.get("on"))
    if day is None:
        return 400, {"error": BAD_DAY}
    return 200, [dict(loan_json(l), days_late=(day - l.due).days) for l in models.overdue(day)]


def list_loans(body, query):
    return 200, [loan_json(l) for l in models.LOANS]


def repair_book(body, query):
    try:
        mended = models.repair((body or {}).get("id"))
    except LookupError as missing:
        return 404, {"error": missing.args[0]}
    except ValueError as whole:
        return 409, {"error": str(whole)}
    return 200, book_json(mended)


def list_damaged(body, query):
    return 200, [book_json(b) for b in models.damaged_books()]
def list_history(body, query):
    wanted = {}
    for name in ("member_id", "book_id"):
        if name in query:
            wanted[name] = int(query[name]) if query[name].isdigit() else 0
    return 200, [{"book_id": loan.book_id, "member_id": loan.member_id, "lent": loan.lent.isoformat(),
                  "returned": back and back.isoformat()} for loan, back in models.history(**wanted)]


def show_stats(body, query):
    top = [{"book_id": b.id, "title": b.title, "loans": n} for b, n in models.popular()]
    return 200, dict(models.stats(), popular=top)


def create_loan(body, query):
    day = parse_day((body or {}).get("on"))
    if day is None:
        return 400, {"error": BAD_DAY}
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    if models.find_member(member_id) is None:
        return 404, {"error": "no such member"}
    if models.find_book(book_id).damage:
        return 409, {"error": "the book is damaged"}
    if models.find_book(book_id).reference:
        return 409, {"error": "the book stays in the library"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    borrower = models.find_member(member_id)
    if borrower.suspended:
        return 409, {"error": "the member is suspended"}
    if models.loans_of(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    if models.next_holder(book_id) not in (None, member_id):
        return 409, {"error": "the book is on hold for another member"}
    loan = models.lend(book_id, member_id)
    models.date_loan(loan, day)
    models.drop_hold(book_id, member_id)
    models.note_loan(loan)
    return 201, loan_json(loan)


def create_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    try:
        position = models.place_hold(book_id, member_id)
    except LookupError as err:
        return 404, {"error": err.args[0]}
    except ValueError as err:
        return 409, {"error": str(err)}
    return 201, {"book_id": book_id, "member_id": member_id, "position": position}


def list_holds(body, query):
    book_id = query.get("book_id", "")
    book = models.find_book(int(book_id)) if book_id.isdigit() else None
    if book is None:
        return 404, {"error": "no such book"}
    return 200, [{"book_id": book.id, "member_id": m, "position": i}
                 for i, m in enumerate(models.holders(book.id), 1)]


def cancel_hold(body, query):
    body = body or {}
    if not models.drop_hold(body.get("book_id"), body.get("member_id")):
        return 404, {"error": "no such hold"}
    return 200, {"book_id": body["book_id"], "member_id": body["member_id"]}


def create_return(body, query):
    body = body or {}
    came_back = parse_day(body.get("on"))
    if came_back is None:
        return 400, {"error": BAD_DAY}
    book_id = body.get("book_id")
    damage = body.get("damage")
    if damage is not None:
        try:
            damage = models.clean_damage(damage)
        except ValueError as err:
            return 400, {"error": str(err)}
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    fine_day = parse_day(body.get("on"))
    if fine_day is None:
        return 400, {"error": BAD_DAY}
    loan = models.give_back(book_id)
    answer = loan_json(loan)
    if damage is not None:
        models.find_book(book_id).damage = damage
    answer["next_member"] = models.next_holder(book_id)
    models.note_return(loan, came_back)
    answer["fine"] = models.charge_fine(loan, fine_day)
    answer["fine"] = models.charge_fine(loan, fine_day)
    models.note_return(loan, came_back)
    return 200, answer


def create_payment(body, query):
    body = body or {}
    member = models.find_member(body.get("member_id"))
    if member is None:
        return 404, {"error": "no such member"}
    try:
        models.pay(member, body.get("amount"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, member_json(member)


def list_fines(body, query):
    return 200, [{"member_id": m.id, "name": m.name, "owes": m.owes} for m in models.debtors()]


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/returns", create_return),
    ("POST", "/members/suspend", suspend_member),
    ("POST", "/members/email", set_email),
    ("GET", "/tags", list_tags),
    ("POST", "/books/rate", rate_book),
    ("GET", "/books/top", list_top),
    ("GET", "/isbn", show_isbn),
    ("POST", "/loans/renew", renew_loan),
    ("GET", "/loans/overdue", list_overdue),
    ("POST", "/books/reference", mark_reference),
    ("GET", "/authors", list_authors),
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
    ("POST", "/books/repair", repair_book),
    ("GET", "/books/damaged", list_damaged),
    ("POST", "/holds", create_hold),
    ("GET", "/holds", list_holds),
    ("POST", "/holds/cancel", cancel_hold),
    ("POST", "/payments", create_payment),
    ("GET", "/fines", list_fines),
    ("POST", "/books/update", update_book),
    ("POST", "/books/remove", delete_book),
    ("GET", "/books/removed", list_removed),
    ("GET", "/history", list_history),
    ("GET", "/stats", show_stats),
    ("POST", "/payments", create_payment),
    ("GET", "/fines", list_fines),
]
