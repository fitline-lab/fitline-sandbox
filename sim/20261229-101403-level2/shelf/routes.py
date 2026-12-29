"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models


def book_json(book):
    rating, count = models.rating_of(book)
    return {
        "rating": rating,
        "ratings": count,
        "id": book.id,
        "available": not models.book_is_out(book),
        "title": book.title,
        "author": book.author,
        "reference": book.reference,
        "isbn": book.isbn,
        "tags": list(book.tags),
    }


def stars_from_text(text):
    """The whole number from 1 to config.MAX_STARS that text holds, or None."""
    try:
        value = int(text)
    except ValueError:
        return None
    return value if models.valid_stars(value) else None


def member_json(member):
    return {
        "id": member.id,
        "name": member.name,
        "owes": member.owes,
        "suspended": member.suspended,
        "loans": len(models.loans_of(member.id)),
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


def list_books(body, query):
    sort = query.get("sort")
    if sort not in (None, "title", "author"):
        return 400, {"error": "sort must be title or author"}
    available = query.get("available")
    if available not in (None, "yes", "no"):
        return 400, {"error": "available must be yes or no"}
    per_page = config.PAGE_SIZE
    if "per_page" in query:
        try:
            per_page = int(query["per_page"])
        except ValueError:
            per_page = 0
        if not 1 <= per_page <= config.MAX_PAGE_SIZE:
            return 400, {"error": "per_page must be a number from 1 to %d"
                          % config.MAX_PAGE_SIZE}
    books = models.select_books(
        text=query.get("q"),
        sort=sort,
        available=None if available is None else available == "yes",
    )
    if "tag" in query:
        tag = query["tag"].strip().lower()
        books = [b for b in books if tag in b.tags]
    reference = query.get("reference")
    if reference == "yes":
        books = [book for book in books if book.reference]
    elif reference == "no":
        books = [book for book in books if not book.reference]
    elif reference is not None:
        return 400, {"error": "reference must be yes or no"}
    if "min_rating" in query:
        minimum = stars_from_text(query["min_rating"])
        if minimum is None:
            return 400, {"error": "min_rating must be a number from 1 to %d" % config.MAX_STARS}
        books = [b for b in books if models.rating_of(b)[0] is not None
                 and models.rating_of(b)[0] >= minimum]
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * per_page
    return 200, [book_json(b) for b in books[start:start + per_page]]


def list_authors(body, query):
    return 200, [{"author": author, "books": count}
                 for author, count in models.authors()]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(
            body.get("title"), body.get("author"), body.get("isbn"),
            tags=body.get("tags", []),
        )
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def rate_book(body, query):
    body = body or {}
    try:
        book = models.rate_book(body.get("id"), body.get("stars"))
    except models.NotFound as err:
        return 404, {"error": str(err)}
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(book)


def top_books(body, query):
    return 200, [book_json(b) for b in models.top_books()]


def list_tags(body, query):
    return 200, [{"tag": tag, "books": count} for tag, count in models.tag_counts()]


def set_book_reference(body, query):
    body = body or {}
    book_id = body.get("id")
    if book_id is None:
        return 400, {"error": "id is needed"}
    book = models.find_book(book_id)
    if book is None:
        return 404, {"error": "no such book"}
    try:
        models.set_reference(book, body.get("reference", True))
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, book_json(book)


def update_book(body, query):
    body = body or {}
    book_id = body.get("id")
    if book_id is None:
        return 400, {"error": "id is needed"}
    book = models.find_book(book_id)
    if book is None:
        return 404, {"error": "no such book"}
    changes = {key: body[key] for key in ("title", "author", "tags") if key in body}
    try:
        models.change_book(book, changes)
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(book)


def remove_book(body, query):
    body = body or {}
    book_id = body.get("id")
    if book_id is None:
        return 400, {"error": "id is needed"}
    book = models.find_book(book_id)
    if book is None:
        return 404, {"error": "no such book"}
    try:
        models.remove_book(book)
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, book_json(book)


def list_removed(body, query):
    return 200, [book_json(b) for b in models.removed_books()]


def find_book_by_isbn(body, query):
    book = models.find_isbn(query.get("isbn"))
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def list_members(body, query):
    members = list(models.MEMBERS)
    if "email" in query:
        members = [m for m in members if m.email == query["email"].strip().lower()]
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
    lent = None
    if body.get("on") is not None:
        try:
            lent = models.parse_date(body["on"])
        except ValueError as err:
            return 400, {"error": str(err)}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    member = models.find_member(member_id)
    if member is None:
        return 404, {"error": "no such member"}
    if models.find_book(book_id).reference:
        return 409, {"error": "the book stays in the library"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    first = models.next_holder(book_id)
    if first is not None and first != member_id:
        return 409, {"error": "the book is on hold for another member"}
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if len(models.loans_of(member_id)) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    loan = models.lend(book_id, member_id, lent)
    models.remember_loan(loan)
    return 201, loan_json(loan)


def suspend_member(body, query):
    body = body or {}
    member_id = body.get("id")
    if member_id is None:
        return 400, {"error": "id is needed"}
    member = models.find_member(member_id)
    if member is None:
        return 404, {"error": "no such member"}
    member.suspended = bool(body.get("suspended", True))
    return 200, member_json(member)


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    on = None
    if body.get("on") is not None:
        try:
            on = models.parse_date(body["on"])
        except ValueError as err:
            return 400, {"error": str(err)}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    loan, fine = models.give_back(book_id, on)
    models.remember_return(book_id, on)
    answer = loan_json(loan)
    answer["fine"] = fine
    answer["next_member"] = models.next_holder(book_id)
    return 200, answer


def list_fines(body, query):
    return 200, [
        {"member_id": m.id, "name": m.name, "owes": m.owes}
        for m in models.fines()
    ]


def create_payment(body, query):
    body = body or {}
    member_id, amount = body.get("member_id"), body.get("amount")
    try:
        member = models.pay(member_id, amount)
    except LookupError as err:
        return 404, {"error": str(err)}
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, member_json(member)


def hold_json(hold):
    return {
        "book_id": hold.book_id,
        "member_id": hold.member_id,
        "position": models.hold_position(hold.book_id, hold.member_id),
    }


def list_holds(body, query):
    book_id = query.get("book_id")
    book = models.find_book(int(book_id)) if book_id and book_id.isdigit() else None
    if book is None:
        return 404, {"error": "no such book"}
    return 200, [hold_json(h) for h in models.holds_of(book.id)]


def create_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    try:
        hold = models.place_hold(book_id, member_id)
    except LookupError as err:
        return 404, {"error": str(err)}
    except ValueError as err:
        return 409, {"error": str(err)}
    return 201, hold_json(hold)


def cancel_hold_route(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    try:
        models.cancel_hold(book_id, member_id)
    except LookupError as err:
        return 404, {"error": str(err)}
    return 200, {"book_id": book_id, "member_id": member_id}


def list_log(body, query):
    kind = query.get("kind")
    if kind is not None and kind not in models.LOG_KINDS:
        return 400, {"error": "kind must be books, members or loans"}
    return 200, [{"number": e.number, "what": e.what}
                 for e in models.log_entries(kind)]


def clear_log(body, query):
    return 200, {"cleared": models.clear_log()}


def renew_loan(body, query):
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
        on = models.today() if "on" not in query else models.parse_date(query["on"])
    except ValueError as err:
        return 400, {"error": str(err)}
    answer = []
    for loan in models.overdue(on):
        row = loan_json(loan)
        row["days_late"] = (on - loan.due).days
        answer.append(row)
    return 200, answer


def history_json(entry):
    return {
        "book_id": entry.book_id,
        "member_id": entry.member_id,
        "lent": entry.lent.isoformat(),
        "returned": None if entry.returned is None else entry.returned.isoformat(),
    }


def list_history(body, query):
    ids = {}
    for key in ("member_id", "book_id"):
        if key in query:
            try:
                ids[key] = int(query[key])
            except ValueError:
                return 400, {"error": "%s must be a number" % key}
    entries = models.history(member_id=ids.get("member_id"),
                             book_id=ids.get("book_id"))
    return 200, [history_json(e) for e in entries]


def show_stats(body, query):
    answer = models.counts()
    answer["popular"] = [{"book_id": book.id, "title": book.title, "loans": count}
                         for book, count in models.popular()]
    return 200, answer


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("POST", "/books/rate", rate_book),
    ("GET", "/books/top", top_books),
    ("GET", "/tags", list_tags),
    ("POST", "/books/reference", set_book_reference),
    ("POST", "/books/update", update_book),
    ("POST", "/books/remove", remove_book),
    ("GET", "/books/removed", list_removed),
    ("GET", "/isbn", find_book_by_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/email", set_member_email),
    ("GET", "/authors", list_authors),
    ("POST", "/members/suspend", suspend_member),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/returns", create_return),
    ("POST", "/loans/renew", renew_loan),
    ("GET", "/loans/overdue", list_overdue),
    ("GET", "/history", list_history),
    ("GET", "/stats", show_stats),
    ("GET", "/fines", list_fines),
    ("POST", "/payments", create_payment),
    ("GET", "/holds", list_holds),
    ("POST", "/holds", create_hold),
    ("POST", "/holds/cancel", cancel_hold_route),
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
]
