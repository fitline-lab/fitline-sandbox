"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from datetime import date

from shelf import config, models


def rate_book(body, query):
    body = body or {}
    try:
        book = models.rate_book(body.get("id"), body.get("stars"))
    except ValueError as err:
        return 400, {"error": str(err)}
    except LookupError as err:
        return 404, {"error": str(err)}
    return 200, book_json(book)


def set_reference(body, query):
    body = body or {}
    book_id = body.get("id")
    if book_id is None:
        return 400, {"error": "id is needed"}
    try:
        book = models.reference_book(book_id, body.get("reference", True))
    except LookupError as err:
        return 404, {"error": str(err)}
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, book_json(book)


def top_books(body, query):
    rated = [b for b in models.BOOKS if models.average_rating(b.id) is not None]
    rated.sort(key=lambda b: (-models.average_rating(b.id), b.id))
    return 200, [book_json(b) for b in rated[:config.TOP_COUNT]]


def log_json(entry):
    return {
        "number": entry.number,
        "what": entry.what,
    }


def list_log(body, query):
    kind = None
    if "kind" in query:
        kind = query["kind"]
        if kind not in models.LOG_KINDS:
            return 400, {"error": "kind must be books, members or loans"}
    return 200, [log_json(e) for e in models.log_entries(kind)]


def clear_log(body, query):
    return 200, {"cleared": models.clear_log()}


def book_json(book):
    return {
        "rating": models.average_rating(book.id),
        "ratings": models.rating_count(book.id),
        "id": book.id,
        "available": not models.is_out(book.id),
        "title": book.title,
        "author": book.author,
        "isbn": book.isbn,
        "damage": book.damage,
        "reference": book.reference,
        "tags": list(book.tags),
    }


def member_json(member):
    return {
        "id": member.id,
        "name": member.name,
        "email": member.email,
        "suspended": member.suspended,
        "loans": models.count_loans(member.id),
        "owes": member.owes,
    }


def loan_json(loan):
    return {
        "book_id": loan.book_id,
        "member_id": loan.member_id,
        "lent": loan.lent.isoformat(),
        "due": loan.due.isoformat(),
        "renewals": loan.renewals,
    }


def parse_stars(text):
    """A whole number from 1 to MAX_STARS, or None."""
    try:
        stars = int(text)
    except (TypeError, ValueError):
        return None
    return stars if 1 <= stars <= config.MAX_STARS else None


def list_books(body, query):
    if "per_page" in query:
        try:
            per_page = int(query["per_page"])
        except ValueError:
            per_page = 0
        if not 1 <= per_page <= config.MAX_PAGE_SIZE:
            message = "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE
            return 400, {"error": message}
    else:
        per_page = config.PAGE_SIZE
    try:
        books = models.find_books(query.get("q"), query.get("sort"), query.get("available"))
    except ValueError as err:
        return 400, {"error": str(err)}
    reference = query.get("reference")
    if reference is not None:
        if reference not in ("yes", "no"):
            return 400, {"error": "reference must be yes or no"}
        wanted = reference == "yes"
        books = [book for book in books if book.reference == wanted]
    if "tag" in query:
        wanted = {b.id for b in models.books_with_tag(query["tag"])}
        books = [b for b in books if b.id in wanted]
    if "min_rating" in query:
        min_rating = parse_stars(query["min_rating"])
        if min_rating is None:
            return 400, {"error": "min_rating must be a number from 1 to %d" % config.MAX_STARS}
        books = [b for b in books
                 if models.average_rating(b.id) is not None
                 and models.average_rating(b.id) >= min_rating]
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * per_page
    return 200, [book_json(b) for b in books[start:start + per_page]]


def list_authors(body, query):
    return 200, [{"author": name, "books": count} for name, count in models.authors()]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(body.get("title"), body.get("author"), body.get("isbn"),
                               tags=body.get("tags"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def update_book(body, query):
    body = body or {}
    changes = {key: body[key] for key in ("title", "author", "tags") if key in body}
    try:
        book = models.update_book(body.get("id"), changes)
    except LookupError as err:
        return 404, {"error": str(err)}
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(book)


def remove_book(body, query):
    body = body or {}
    try:
        book = models.remove_book(body.get("id"))
    except models.BookOut as err:
        return 409, {"error": str(err)}
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def list_removed(body, query):
    return 200, [book_json(b) for b in models.removed_books()]


def list_tags(body, query):
    return 200, [{"tag": tag, "books": n} for tag, n in models.tag_counts()]


def find_book_by_isbn(body, query):
    book = models.find_isbn(query.get("isbn", ""))
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def list_members(body, query):
    members = list(models.MEMBERS)
    if "email" in query:
        email = query["email"].strip().lower()
        members = [m for m in members if m.email == email]
    if query.get("suspended") == "yes":
        members = [m for m in members if m.suspended]
    return 200, [member_json(m) for m in members]


def create_member(body, query):
    body = body or {}
    try:
        member = models.add_member(body.get("name"), body.get("email"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, member_json(member)


def update_member_email(body, query):
    body = body or {}
    member = models.find_member(body.get("id"))
    if member is None:
        return 404, {"error": "no such member"}
    try:
        models.set_member_email(member, body.get("email"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, member_json(member)


def list_loans(body, query):
    return 200, [loan_json(l) for l in models.LOANS]


def create_loan(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    book = models.find_book(book_id)
    if book.reference:
        return 409, {"error": "the book stays in the library"}
    if models.find_member(member_id) is None:
        return 404, {"error": "no such member"}
    try:
        on = models.parse_date(body["on"]) if body.get("on") is not None else None
    except ValueError as err:
        return 400, {"error": str(err)}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    if models.find_book(book_id).damage is not None:
        return 409, {"error": "the book is damaged"}
    member = models.find_member(member_id)
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.count_loans(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    queue = models.holds_for(book_id)
    if queue and queue[0].member_id != member_id:
        return 409, {"error": "the book is on hold for another member"}
    loan = models.lend(book_id, member_id, on)
    models.end_hold(book_id, member_id)
    return 201, loan_json(loan)


def suspend_member(body, query):
    body = body or {}
    member_id = body.get("id")
    if member_id is None:
        return 400, {"error": "id is needed"}
    flag = body.get("suspended")
    suspended = True if flag is None else bool(flag)
    member = models.suspend_member(member_id, suspended)
    if member is None:
        return 404, {"error": "no such member"}
    return 200, member_json(member)


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    try:
        on = models.parse_date(body["on"]) if body.get("on") is not None else date.today()
    except ValueError as err:
        return 400, {"error": str(err)}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    damage = body.get("damage")
    if damage is not None:
        damage = str(damage).strip()
        if not 1 <= len(damage) <= config.MAX_DAMAGE_LENGTH:
            return 400, {"error": "damage must be a short text"}
    loan = models.give_back(book_id, on)
    book = models.find_book(book_id)
    book.damage = damage
    fine = models.fine_for(loan, on)
    if fine:
        models.find_member(loan.member_id).owes += fine
    answer = dict(loan_json(loan), fine=fine)
    queue = models.holds_for(book_id)
    answer["next_member"] = queue[0].member_id if queue else None
    return 200, answer


def list_damaged(body, query):
    return 200, [book_json(b) for b in models.BOOKS if b.damage is not None]


def repair_book(body, query):
    book_id = (body or {}).get("id")
    book = models.find_book(book_id)
    if book is None:
        return 404, {"error": "no such book"}
    if book.damage is None:
        return 409, {"error": "the book is not damaged"}
    book.damage = None
    return 200, book_json(book)


def create_payment(body, query):
    body = body or {}
    try:
        member = models.pay(body.get("member_id"), body.get("amount"))
    except LookupError as err:
        return 404, {"error": str(err)}
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, member_json(member)


def list_fines(body, query):
    return 200, [{"member_id": m.id, "name": m.name, "owes": m.owes}
                 for m in models.members_who_owe()]


def hold_json(hold, position):
    return {
        "book_id": hold.book_id,
        "member_id": hold.member_id,
        "position": position,
    }


def list_holds(body, query):
    if "book_id" not in query:
        return 400, {"error": "book_id is needed"}
    try:
        book_id = int(query["book_id"])
    except ValueError:
        return 404, {"error": "no such book"}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    queue = models.holds_for(book_id)
    return 200, [hold_json(h, position) for position, h in enumerate(queue, 1)]


def create_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    member = models.find_member(member_id)
    if member is None:
        return 404, {"error": "no such member"}
    loan = models.find_loan(book_id)
    if loan is None and not models.holds_for(book_id):
        return 409, {"error": "the book is available"}
    if loan is not None and loan.member_id == member_id:
        return 409, {"error": "the member has the book"}
    if models.find_hold(book_id, member_id) is not None:
        return 409, {"error": "already on hold"}
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.count_holds(member_id) >= config.MAX_HOLDS:
        return 409, {"error": "the member has too many holds"}
    hold = models.add_hold(book_id, member_id)
    return 201, hold_json(hold, models.hold_position(book_id, member_id))


def cancel_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    if models.cancel_hold(book_id, member_id) is None:
        return 404, {"error": "no such hold"}
    return 200, {"book_id": book_id, "member_id": member_id}


def create_renewal(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    try:
        loan = models.renew(book_id)
    except models.NotOut as err:
        return 404, {"error": str(err)}
    except models.NoRenewalsLeft as err:
        return 409, {"error": str(err)}
    return 200, loan_json(loan)


def list_overdue(body, query):
    try:
        on = models.parse_date(query["on"]) if "on" in query else date.today()
    except ValueError as err:
        return 400, {"error": str(err)}
    answer = []
    for loan, days_late in models.overdue(on):
        answer.append(dict(loan_json(loan), days_late=days_late))
    return 200, answer


def history_json(entry):
    return {
        "book_id": entry.book_id,
        "member_id": entry.member_id,
        "lent": entry.lent.isoformat(),
        "returned": entry.returned.isoformat() if entry.returned is not None else None,
    }


def list_history(body, query):
    filters = {}
    for key in ("member_id", "book_id"):
        if key in query:
            try:
                filters[key] = int(query[key])
            except ValueError:
                return 400, {"error": "%s must be a whole number" % key}
    return 200, [history_json(e) for e in models.history(**filters)]


def stats(body, query):
    popular = [{"book_id": book.id, "title": book.title, "loans": count}
               for book, count in models.popular()]
    return 200, {
        "books": len(models.BOOKS),
        "members": len(models.MEMBERS),
        "loans": len(models.LOANS),
        "returns": models.returns_count(),
        "popular": popular,
    }


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
    ("GET", "/books", list_books),
    ("GET", "/books/top", top_books),
    ("POST", "/books/rate", rate_book),
    ("POST", "/books/update", update_book),
    ("POST", "/books/remove", remove_book),
    ("GET", "/books/removed", list_removed),
    ("POST", "/books", create_book),
    ("GET", "/tags", list_tags),
    ("GET", "/isbn", find_book_by_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/email", update_member_email),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/loans/renew", create_renewal),
    ("GET", "/loans/overdue", list_overdue),
    ("POST", "/returns", create_return),
    ("GET", "/history", list_history),
    ("GET", "/stats", stats),
    ("GET", "/books/damaged", list_damaged),
    ("POST", "/books/repair", repair_book),
    ("POST", "/books/reference", set_reference),
    ("GET", "/authors", list_authors),
    ("POST", "/members/suspend", suspend_member),
    ("POST", "/payments", create_payment),
    ("GET", "/fines", list_fines),
    ("GET", "/holds", list_holds),
    ("POST", "/holds", create_hold),
    ("POST", "/holds/cancel", cancel_hold),
]
