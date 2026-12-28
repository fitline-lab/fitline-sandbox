"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models


def book_json(book):
    rating, count = models.rating_of(book.id)
    return {
        "rating": rating,
        "ratings": count,
        "id": book.id,
        "available": not models.is_out(book.id),
        "title": book.title,
        "author": book.author,
        "reference": book.reference,
        "isbn": book.isbn,
        "tags": list(book.tags),
    }


def page_size(query):
    """The per_page value, or config.PAGE_SIZE. Raise ValueError when it is out of range."""
    raw = query.get("per_page")
    if raw is None:
        return config.PAGE_SIZE
    try:
        size = int(raw)
    except ValueError:
        size = 0
    if not 1 <= size <= config.MAX_PAGE_SIZE:
        raise ValueError("per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE)
    return size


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


def list_books(body, query):
    books = list(models.BOOKS)
    if "min_rating" in query:
        try:
            least = int(query["min_rating"])
        except ValueError:
            least = None
        if least is None or not 1 <= least <= config.MAX_STARS:
            message = "min_rating must be a number from 1 to %d" % config.MAX_STARS
            return 400, {"error": message}
        books = [b for b in books
                 if models.rating_of(b.id)[0] is not None
                 and models.rating_of(b.id)[0] >= least]
    if "reference" in query:
        if query["reference"] not in ("yes", "no"):
            return 400, {"error": "reference must be yes or no"}
        want_reference = query["reference"] == "yes"
        books = [book for book in books if book.reference == want_reference]
    if "tag" in query:
        books = models.books_with_tag(query["tag"], books)
    try:
        books = models.select_books(
            books,
            q=query.get("q"),
            sort=query.get("sort"),
            available=query.get("available"),
        )
        size = page_size(query)
    except ValueError as err:
        return 400, {"error": str(err)}
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * size
    return 200, [book_json(b) for b in books[start:start + size]]


def list_authors(body, query):
    return 200, [{"author": name, "books": n} for name, n in models.authors()]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(
            body.get("title"), body.get("author"), body.get("isbn"), body.get("tags")
        )
    except ValueError as err:
        return 400, {"error": str(err)}
    models.log("added book %d" % book.id)
    return 201, book_json(book)


def update_book(body, query):
    body = body or {}
    if body.get("id") is None:
        return 400, {"error": "id is needed"}
    changes = {key: body[key] for key in ("title", "author", "tags") if key in body}
    try:
        book = models.change_book(body["id"], **changes)
    except ValueError as err:
        message = str(err)
        status = 404 if message == "no such book" else 400
        return status, {"error": message}
    return 200, book_json(book)


def remove_book(body, query):
    body = body or {}
    if body.get("id") is None:
        return 400, {"error": "id is needed"}
    try:
        book = models.remove_book(body["id"])
    except ValueError as err:
        message = str(err)
        status = 409 if message == "the book is out" else 404
        return status, {"error": message}
    return 200, book_json(book)


def list_removed(body, query):
    return 200, [book_json(b) for b in models.REMOVED]


def list_tags(body, query):
    return 200, [{"tag": tag, "books": count} for tag, count in models.tag_counts()]


def find_isbn(body, query):
    book = models.find_book_by_isbn(query.get("isbn"))
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def rate_book(body, query):
    body = body or {}
    try:
        book = models.rate_book(body.get("id"), body.get("stars"))
    except LookupError as err:
        return 404, {"error": str(err)}
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(book)


def top_books(body, query):
    books = models.top_books(config.TOP_COUNT)
    return 200, [book_json(b) for b in books]


def list_members(body, query):
    members = list(models.MEMBERS)
    if "email" in query:
        email = query["email"].strip().lower()
        members = [m for m in members if m.email == email]
    if query.get("suspended") == "yes":
        members = [m for m in members if m.suspended]
    return 200, [member_json(m) for m in members]


def suspend_member(body, query):
    body = body or {}
    member_id = body.get("id")
    if member_id is None:
        return 400, {"error": "id is needed"}
    member = models.find_member(member_id)
    if member is None:
        return 404, {"error": "no such member"}
    suspended = bool(body.get("suspended", True))
    models.set_suspended(member, suspended)
    return 200, member_json(member)


def create_member(body, query):
    body = body or {}
    try:
        member = models.add_member(body.get("name"), body.get("email"))
    except ValueError as err:
        return 400, {"error": str(err)}
    models.log("added member %d" % member.id)
    return 201, member_json(member)


def set_member_email(body, query):
    body = body or {}
    member_id = body.get("id")
    if models.find_member(member_id) is None:
        return 404, {"error": "no such member"}
    try:
        member = models.set_member_email(member_id, body.get("email"))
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
    on = body.get("on")
    if on is not None:
        try:
            on = models.parse_date(on)
        except ValueError as err:
            return 400, {"error": str(err)}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    if models.find_member(member_id) is None:
        return 404, {"error": "no such member"}
    if models.find_book(book_id).reference:
        return 409, {"error": "the book stays in the library"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    queue = models.holds_for(book_id)
    if queue and queue[0].member_id != member_id:
        return 409, {"error": "the book is on hold for another member"}
    member = models.find_member(member_id)
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.count_loans(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    loan = models.lend(book_id, member_id, on)
    hold = models.find_hold(book_id, member_id)
    if hold is not None:
        models.remove_hold(hold)
    return 201, loan_json(loan)


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    on = body.get("on")
    if on is not None:
        try:
            on = models.parse_date(on)
        except ValueError as err:
            return 400, {"error": str(err)}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    fine = models.fine_for(models.find_loan(book_id), on)
    loan = models.give_back(book_id, on)
    models.add_fine(loan.member_id, fine)
    answer = loan_json(loan)
    answer["fine"] = fine
    queue = models.holds_for(book_id)
    answer["next_member"] = queue[0].member_id if queue else None
    return 200, answer


def create_payment(body, query):
    body = body or {}
    member = models.find_member(body.get("member_id"))
    if member is None:
        return 404, {"error": "no such member"}
    amount = body.get("amount")
    if type(amount) is not int or amount < 1:
        return 400, {"error": "amount must be a whole number above 0"}
    try:
        models.pay(member, amount)
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, member_json(member)


def list_fines(body, query):
    return 200, [
        {"member_id": m.id, "name": m.name, "owes": m.owes} for m in models.debtors()
    ]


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
    on = query.get("on")
    try:
        on = None if on is None else models.parse_date(on)
    except ValueError as err:
        return 400, {"error": str(err)}
    answer = []
    for loan, days in models.overdue(on):
        item = loan_json(loan)
        item["days_late"] = days
        answer.append(item)
    return 200, answer


def history_json(loan):
    return {
        "book_id": loan.book_id,
        "member_id": loan.member_id,
        "lent": loan.lent.isoformat(),
        "returned": None if loan.returned is None else loan.returned.isoformat(),
    }


def list_history(body, query):
    filters = {}
    for name in ("member_id", "book_id"):
        if name in query:
            try:
                filters[name] = int(query[name])
            except ValueError:
                return 400, {"error": "%s must be a number" % name}
    return 200, [history_json(l) for l in models.history(**filters)]


def get_stats(body, query):
    popular = [{"book_id": book.id, "title": book.title, "loans": n}
               for book, n in models.popular_books()]
    return 200, {
        "books": len(models.BOOKS),
        "members": len(models.MEMBERS),
        "loans": len(models.LOANS),
        "returns": models.count_returns(),
        "popular": popular,
    }


def hold_json(hold, position):
    return {
        "book_id": hold.book_id,
        "member_id": hold.member_id,
        "position": position,
    }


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
    models.add_hold(book_id, member_id)
    position = len(models.holds_for(book_id))
    return 201, hold_json(models.find_hold(book_id, member_id), position)


def list_holds(body, query):
    try:
        book_id = int(query.get("book_id"))
    except (TypeError, ValueError):
        book_id = None
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    queue = models.holds_for(book_id)
    return 200, [hold_json(h, i) for i, h in enumerate(queue, 1)]


def cancel_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    hold = models.find_hold(book_id, member_id)
    if hold is None:
        return 404, {"error": "no such hold"}
    models.remove_hold(hold)
    return 200, {"book_id": book_id, "member_id": member_id}


def set_book_reference(body, query):
    body = body or {}
    if body.get("id") is None:
        return 400, {"error": "id is needed"}
    reference = body.get("reference", True)
    try:
        book = models.set_reference(body["id"], reference)
    except ValueError as err:
        message = str(err)
        status = 409 if message in ("the book is out", "too many reference books") else 404
        return status, {"error": message}
    return 200, book_json(book)


def log_json(entry):
    return {"number": entry.number, "what": entry.what}


def list_log(body, query):
    kind = query.get("kind")
    if kind is not None and kind not in ("books", "members", "loans"):
        return 400, {"error": "kind must be books, members or loans"}
    entries = list(reversed(models.LOG))
    if kind == "books":
        entries = [entry for entry in entries if entry.what.startswith("added book ")]
    elif kind == "members":
        entries = [entry for entry in entries if entry.what.startswith("added member ")]
    elif kind == "loans":
        entries = [entry for entry in entries
                   if entry.what.startswith("lent book ") or entry.what.startswith("book ")]
    return 200, [log_json(entry) for entry in entries]


def clear_log(body, query):
    count = len(models.LOG)
    models.LOG.clear()
    return 200, {"cleared": count}


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/history", list_history),
    ("GET", "/stats", get_stats),
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("GET", "/tags", list_tags),
    ("POST", "/books/reference", set_book_reference),
    ("POST", "/books/update", update_book),
    ("POST", "/books/remove", remove_book),
    ("GET", "/books/removed", list_removed),
    ("GET", "/isbn", find_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/email", set_member_email),
    ("POST", "/members/suspend", suspend_member),
    ("POST", "/payments", create_payment),
    ("GET", "/fines", list_fines),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/loans/renew", create_renewal),
    ("GET", "/loans/overdue", list_overdue),
    ("POST", "/returns", create_return),
    ("POST", "/books/rate", rate_book),
    ("GET", "/books/top", top_books),
    ("GET", "/authors", list_authors),
    ("POST", "/holds", create_hold),
    ("GET", "/holds", list_holds),
    ("POST", "/holds/cancel", cancel_hold),
]
