"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models


def book_json(book):
    rating, count = models.rating_of(book.id)
    return {
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "rating": rating,
        "ratings": count,
        "tags": list(book.tags),
        "available": not models.is_out(book.id),
        "reference": book.reference,
        "isbn": book.isbn,
    }


def member_json(member):
    return {
        "id": member.id,
        "name": member.name,
        "email": member.email,
        "suspended": member.suspended,
        "loans": models.loans_of(member.id),
        "owes": member.owes,
    }


def loan_json(loan):
    return {
        "book_id": loan.book_id,
        "member_id": loan.member_id,
        "lent": loan.lent,
        "due": loan.due,
        "renewals": loan.renewals,
    }


def list_books(body, query):
    text = query.get("q")
    sort = query.get("sort")
    if sort is not None and sort not in ("title", "author"):
        return 400, {"error": "sort must be title or author"}
    available = query.get("available")
    if available not in (None, "yes", "no"):
        return 400, {"error": "available must be yes or no"}
    reference = query.get("reference")
    if reference not in (None, "yes", "no"):
        return 400, {"error": "reference must be yes or no"}
    if available is not None:
        available = available == "yes"
    size = config.PAGE_SIZE
    if "per_page" in query:
        try:
            size = int(query["per_page"])
        except ValueError:
            size = 0
        if not 1 <= size <= config.MAX_PAGE_SIZE:
            message = "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE
            return 400, {"error": message}
    books = models.find_books(text=text, sort=sort, available=available)
    if "tag" in query:
        wanted = query["tag"].strip().lower()
        books = [b for b in books if wanted in b.tags]
    if "min_rating" in query:
        try:
            minimum = int(query["min_rating"])
        except ValueError:
            minimum = 0
        if not 1 <= minimum <= config.MAX_STARS:
            return 400, {"error": "min_rating must be a number from 1 to %d" % config.MAX_STARS}
        books = [b for b in books if _rated_at_least(b, minimum)]
    if reference is not None:
        books = [book for book in books if book.reference == (reference == "yes")]
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * size
    return 200, [book_json(b) for b in books[start:start + size]]


def _rated_at_least(book, minimum):
    rating, _ = models.rating_of(book.id)
    return rating is not None and rating >= minimum


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(
            body.get("title"), body.get("author"), body.get("isbn"), body.get("tags"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def rate_book(body, query):
    body = body or {}
    book_id = body.get("id")
    book = models.find_book(book_id)
    if book is None:
        return 404, {"error": "no such book"}
    try:
        models.add_rating(book_id, body.get("stars"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(book)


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


def top_books(body, query):
    return 200, [book_json(b) for b in models.top_rated()]


def remove_book(body, query):
    body = body or {}
    try:
        book = models.remove_book(body.get("id"))
    except LookupError as err:
        return 404, {"error": str(err)}
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, book_json(book)


def list_removed_books(body, query):
    return 200, [book_json(book) for book in models.REMOVED_BOOKS]


def list_tags(body, query):
    return 200, [{"tag": tag, "books": count} for tag, count in models.tag_counts()]


def list_authors(body, query):
    return 200, [{"author": name, "books": count} for name, count in models.authors()]


def set_reference(body, query):
    body = body or {}
    try:
        book = models.set_reference(body.get("id"), body.get("reference", True))
    except ValueError as err:
        message = str(err)
        status = 409 if message in ("the book is out", "too many reference books") else 404 if message == "no such book" else 400
        return status, {"error": message}
    return 200, book_json(book)


def find_book_by_isbn(body, query):
    book = models.find_isbn(query.get("isbn"))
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


def set_member_email(body, query):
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
    try:
        lent = models.parse_date(body["on"]) if body.get("on") is not None else None
    except ValueError as err:
        return 400, {"error": str(err)}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    member = models.find_member(member_id)
    if member is None:
        return 404, {"error": "no such member"}
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.find_book(book_id).reference:
        return 409, {"error": "the book stays in the library"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    waiting = models.holds_for(book_id)
    if waiting and waiting[0].member_id != member_id:
        return 409, {"error": "the book is on hold for another member"}
    if models.loans_of(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    loan = models.lend(book_id, member_id, lent)
    models.cancel_hold(book_id, member_id)
    return 201, loan_json(loan)


def suspend_member(body, query):
    body = body or {}
    member_id = body.get("id")
    if member_id is None:
        return 400, {"error": "id is needed"}
    member = models.find_member(member_id)
    if member is None:
        return 404, {"error": "no such member"}
    models.set_suspended(member, bool(body.get("suspended", True)))
    return 200, member_json(member)


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    try:
        on = models.parse_date(body["on"]) if body.get("on") is not None else models.today()
    except ValueError as err:
        return 400, {"error": str(err)}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    loan = models.find_loan(book_id)
    fine = models.fine_for(models.parse_date(loan.due), on)
    models.give_back(book_id, on)
    models.charge(loan.member_id, fine)
    answer = loan_json(loan)
    answer["fine"] = fine
    waiting = models.holds_for(book_id)
    answer["next_member"] = waiting[0].member_id if waiting else None
    return 200, answer


def list_fines(body, query):
    return 200, [{"member_id": m.id, "name": m.name, "owes": m.owes}
                 for m in models.debtors()]


def create_payment(body, query):
    body = body or {}
    try:
        member = models.pay(body.get("member_id"), body.get("amount"))
    except LookupError as err:
        return 404, {"error": str(err)}
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, member_json(member)


def log_json(entry):
    return {"number": entry.number, "what": entry.what}


def list_log(body, query):
    kind = query.get("kind")
    if kind is not None and kind not in ("books", "members", "loans"):
        return 400, {"error": "kind must be books, members or loans"}
    entries = models.LOGS
    if kind == "books":
        entries = [entry for entry in entries if entry.what.startswith("added book ")]
    elif kind == "members":
        entries = [entry for entry in entries if entry.what.startswith("added member ")]
    elif kind == "loans":
        entries = [entry for entry in entries
                   if entry.what.startswith("lent book ") or entry.what.startswith("book ")]
    return 200, [log_json(entry) for entry in reversed(entries)]


def clear_log(body, query):
    count = len(models.LOGS)
    models.LOGS.clear()
    return 200, {"cleared": count}

def create_renewal(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    try:
        loan = models.renew(book_id)
    except LookupError as err:
        return 404, {"error": str(err)}
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, loan_json(loan)


def list_overdue(body, query):
    try:
        on = models.parse_date(query["on"]) if "on" in query else models.today()
    except ValueError as err:
        return 400, {"error": str(err)}
    answer = []
    for loan, days in models.overdue(on):
        item = loan_json(loan)
        item["days_late"] = days
        answer.append(item)
    return 200, answer


def hold_json(hold, position):
    return {"book_id": hold.book_id, "member_id": hold.member_id, "position": position}


def _int_or_none(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def list_holds(body, query):
    book = models.find_book(_int_or_none(query.get("book_id")))
    if book is None:
        return 404, {"error": "no such book"}
    waiting = models.holds_for(book.id)
    return 200, [hold_json(h, i) for i, h in enumerate(waiting, start=1)]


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
    if models.holds_of(member_id) >= config.MAX_HOLDS:
        return 409, {"error": "the member has too many holds"}
    models.add_hold(book_id, member_id)
    position = models.hold_position(book_id, member_id)
    return 201, hold_json(models.find_hold(book_id, member_id), position)


def cancel_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    if models.cancel_hold(book_id, member_id) is None:
        return 404, {"error": "no such hold"}
    return 200, {"book_id": book_id, "member_id": member_id}


def history_json(entry):
    return {
        "book_id": entry.book_id,
        "member_id": entry.member_id,
        "lent": entry.lent,
        "returned": entry.returned,
    }


def list_history(body, query):
    filters = {}
    for key in ("member_id", "book_id"):
        if key in query:
            value = _int_or_none(query[key])
            if value is None:
                return 200, []
            filters[key] = value
    return 200, [history_json(h) for h in models.history(**filters)]


def show_stats(body, query):
    top = []
    for book_id, count in models.popular():
        book = models.find_book(book_id)
        if book is None:
            book = next((b for b in models.REMOVED_BOOKS if b.id == book_id), None)
        top.append({"book_id": book_id, "title": book.title if book else None, "loans": count})
    return 200, {
        "books": len(models.BOOKS),
        "members": len(models.MEMBERS),
        "loans": len(models.LOANS),
        "returns": models.returns_count(),
        "popular": top,
    }


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("POST", "/books/rate", rate_book),
    ("GET", "/books/top", top_books),
    ("POST", "/books/update", update_book),
    ("POST", "/books/remove", remove_book),
    ("GET", "/books/removed", list_removed_books),
    ("GET", "/tags", list_tags),
    ("GET", "/authors", list_authors),
    ("POST", "/books/reference", set_reference),
    ("GET", "/isbn", find_book_by_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/email", set_member_email),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/loans/renew", create_renewal),
    ("GET", "/loans/overdue", list_overdue),
    ("POST", "/returns", create_return),
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
    ("POST", "/members/suspend", suspend_member),
    ("GET", "/holds", list_holds),
    ("POST", "/holds", create_hold),
    ("POST", "/holds/cancel", cancel_hold),
    ("GET", "/history", list_history),
    ("GET", "/stats", show_stats),
    ("GET", "/fines", list_fines),
    ("POST", "/payments", create_payment),
]
