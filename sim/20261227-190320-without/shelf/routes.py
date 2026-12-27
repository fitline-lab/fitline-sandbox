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
        "available": not models.is_out(book.id),
        "isbn": book.isbn,
        "damage": book.damage,
        "tags": list(book.tags),
    }


def valid_stars(stars):
    """True for a whole number from 1 to MAX_STARS (a JSON bool or a float is not one)."""
    return type(stars) is int and 1 <= stars <= config.MAX_STARS


def member_json(member):
    return {
        "id": member.id,
        "name": member.name,
        "owes": member.owes,
        "email": member.email,
        "suspended": member.suspended,
        "loans": models.loan_count(member.id),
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
    sort = query.get("sort")
    if sort is not None and sort not in ("title", "author"):
        return 400, {"error": "sort must be title or author"}
    available = query.get("available")
    if available not in (None, "yes", "no"):
        return 400, {"error": "available must be yes or no"}
    size = config.PAGE_SIZE
    if "per_page" in query:
        try:
            size = int(query["per_page"])
        except ValueError:
            size = 0
        if not 1 <= size <= config.MAX_PAGE_SIZE:
            message = "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE
            return 400, {"error": message}
    books = models.find_books(
        query.get("q"),
        sort,
        None if available is None else available == "yes",
    )
    if "tag" in query:
        tag = query["tag"].strip().lower()
        books = [b for b in books if tag in b.tags]
    if "min_rating" in query:
        try:
            low = int(query["min_rating"])
        except ValueError:
            low = 0
        if not 1 <= low <= config.MAX_STARS:
            return 400, {"error": "min_rating must be a number from 1 to %d" % config.MAX_STARS}
        books = [b for b in books if (models.rating_of(b.id)[0] or 0) >= low]
    page = max(int(query.get("page") or "1"), 1)
    start = (page - 1) * size
    return 200, [book_json(b) for b in books[start:start + size]]


def update_book(body, query):
    body = body or {}
    book_id = body.get("id")
    if book_id is None:
        return 400, {"error": "id is needed"}
    changes = {key: body[key] for key in ("title", "author", "tags") if key in body}
    try:
        book = models.update_book(book_id, changes)
    except KeyError:
        return 404, {"error": "no such book"}
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(book)


def remove_book(body, query):
    body = body or {}
    book_id = body.get("id")
    if book_id is None:
        return 400, {"error": "id is needed"}
    try:
        book = models.remove_book(book_id)
    except KeyError:
        return 404, {"error": "no such book"}
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, book_json(book)


def list_removed(body, query):
    return 200, [book_json(b) for b in models.REMOVED]


def list_damaged(body, query):
    return 200, [book_json(b) for b in models.BOOKS if b.damage is not None]


def repair_book(body, query):
    book = models.find_book((body or {}).get("id"))
    if book is None:
        return 404, {"error": "no such book"}
    if book.damage is None:
        return 409, {"error": "the book is not damaged"}
    book.damage = None
    return 200, book_json(book)


def list_authors(body, query):
    return 200, [{"author": name, "books": count} for name, count in models.authors()]


def create_rating(body, query):
    body = body or {}
    stars = body.get("stars")
    if not valid_stars(stars):
        return 400, {"error": "stars must be a number from 1 to %d" % config.MAX_STARS}
    book = models.find_book(body.get("id"))
    if book is None:
        return 404, {"error": "no such book"}
    models.rate(book.id, stars)
    return 200, book_json(book)


def top_books(body, query):
    return 200, [book_json(b) for b in models.top_books(config.TOP_COUNT)]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(
            body.get("title"), body.get("author"),
            isbn=body.get("isbn"), tags=body.get("tags"),
        )
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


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
        wanted = query["email"].strip().lower()
        members = [m for m in members if m.email == wanted]
    if query.get("suspended") == "yes":
        members = [m for m in members if m.suspended]
    return 200, [member_json(m) for m in members]


def suspend_member(body, query):
    body = body or {}
    member_id = body.get("id")
    if member_id is None:
        return 400, {"error": "id is needed"}
    member = models.set_suspended(member_id, body.get("suspended", True))
    if member is None:
        return 404, {"error": "no such member"}
    return 200, member_json(member)


def create_member(body, query):
    body = body or {}
    try:
        member = models.add_member(body.get("name"), body.get("email"))
    except ValueError as err:
        return 400, {"error": str(err)}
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


def list_loans(body, query):
    return 200, [loan_json(l) for l in models.LOANS]

def list_log(body, query):
    kind = query.get("kind")
    if kind is not None and kind not in ("books", "members", "loans"):
        return 400, {"error": "kind must be books, members or loans"}
    entries = reversed(models.LOG)
    if kind:
        entries = (e for e in entries if models.log_kind(e) == kind)
    return 200, [{"number": e.number, "what": e.what} for e in entries]

def clear_log(body, query):
    return 200, {"cleared": models.clear_log()}


def create_loan(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    on = body.get("on")
    if on is not None:
        try:
            models.parse_date(on)
        except ValueError as err:
            return 400, {"error": str(err)}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    if models.find_member(member_id) is None:
        return 404, {"error": "no such member"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    if models.find_book(book_id).damage is not None:
        return 409, {"error": "the book is damaged"}
    queue = models.holds_for(book_id)
    if queue and queue[0].member_id != member_id:
        return 409, {"error": "the book is on hold for another member"}
    member = models.find_member(member_id)
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.loan_count(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    loan = models.lend(book_id, member_id, on)
    models.cancel_hold(book_id, member_id)  # the hold, if any, ends when the member borrows
    return 201, loan_json(loan)


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    on = body.get("on")
    if on is None:
        on = models.today_text()
    try:
        on = models.parse_date(on).isoformat()
    except ValueError as err:
        return 400, {"error": str(err)}
    loan = models.find_loan(book_id)
    if loan is None:
        return 404, {"error": "the book is not out"}
    damage = body.get("damage")
    if damage is not None:
        damage = str(damage).strip()
        if not 1 <= len(damage) <= config.MAX_DAMAGE_LENGTH:
            return 400, {"error": "damage must be a short text"}
    fine = models.fine_for(loan, on)
    models.give_back(book_id, on, damage)
    models.charge(loan.member_id, fine)
    answer = dict(loan_json(loan), fine=fine)
    queue = models.holds_for(book_id)
    answer["next_member"] = queue[0].member_id if queue else None
    if "damage" in body:
        return 200, {"book_id": loan.book_id, "member_id": loan.member_id}
    return 200, answer


def history_json(record):
    return {
        "book_id": record.book_id,
        "member_id": record.member_id,
        "lent": record.lent,
        "returned": record.returned,
    }


def list_history(body, query):
    filters = {}
    for key in ("member_id", "book_id"):
        if key in query:
            try:
                filters[key] = int(query[key])
            except ValueError:
                return 400, {"error": "%s must be a number" % key}
    records = models.history(**filters)
    return 200, [history_json(r) for r in records[:config.HISTORY_LIMIT]]


def show_stats(body, query):
    popular = [
        {"book_id": book_id, "title": models.find_book(book_id).title, "loans": count}
        for book_id, count in models.popular(config.POPULAR_COUNT)
    ]
    return 200, {
        "books": len(models.BOOKS),
        "members": len(models.MEMBERS),
        "loans": len(models.LOANS),
        "returns": models.returns_count(),
        "popular": popular,
    }


def list_fines(body, query):
    return 200, [{"member_id": m.id, "name": m.name, "owes": m.owes}
                 for m in models.owing_members()]


def whole_amount(value):
    """The amount as an int when it is a whole number of 1 or more, else None."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        return None
    return value


def create_payment(body, query):
    body = body or {}
    amount = whole_amount(body.get("amount"))
    if amount is None:
        return 400, {"error": "amount must be a whole number above 0"}
    member = models.find_member(body.get("member_id"))
    if member is None:
        return 404, {"error": "no such member"}
    if amount > member.owes:
        return 400, {"error": "that is more than the member owes"}
    models.pay(member, amount)
    return 200, member_json(member)


def renew_loan(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    loan = models.find_loan(book_id)
    if loan is None:
        return 404, {"error": "the book is not out"}
    if loan.renewals >= config.MAX_RENEWALS:
        return 409, {"error": "no renewals left"}
    loan = models.renew(book_id)
    return 200, loan_json(loan)


def list_overdue(body, query):
    on = query.get("on")
    if on is None:
        on = models.today_text()
    try:
        on = models.parse_date(on).isoformat()
    except ValueError as err:
        return 400, {"error": str(err)}
    late = models.overdue_loans(on)
    return 200, [dict(loan_json(l), days_late=models.days_late(l, on)) for l in late]


def hold_json(hold, position):
    return {"book_id": hold.book_id, "member_id": hold.member_id, "position": position}


def list_holds(body, query):
    try:
        book_id = int(query.get("book_id"))
    except (TypeError, ValueError):
        return 404, {"error": "no such book"}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    queue = models.holds_for(book_id)
    return 200, [hold_json(h, i) for i, h in enumerate(queue, 1)]


def create_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    problem = models.hold_error(book_id, member_id)
    if problem is not None:
        status, message = problem
        return status, {"error": message}
    position = models.add_hold(book_id, member_id)
    return 201, hold_json(models.Hold(book_id, member_id), position)


def cancel_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    hold = models.cancel_hold(book_id, member_id)
    if hold is None:
        return 404, {"error": "no such hold"}
    return 200, {"book_id": hold.book_id, "member_id": hold.member_id}


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("POST", "/books/update", update_book),
    ("POST", "/books/remove", remove_book),
    ("GET", "/books/removed", list_removed),
    ("GET", "/books/damaged", list_damaged),
    ("POST", "/books/repair", repair_book),
    ("GET", "/authors", list_authors),
    ("GET", "/isbn", find_book_by_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/email", set_email),
    ("POST", "/members/suspend", suspend_member),
    ("GET", "/loans", list_loans),
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
    ("POST", "/loans", create_loan),
    ("POST", "/loans/renew", renew_loan),
    ("GET", "/loans/overdue", list_overdue),
    ("POST", "/returns", create_return),
    ("GET", "/history", list_history),
    ("GET", "/stats", show_stats),
    ("GET", "/holds", list_holds),
    ("POST", "/holds", create_hold),
    ("POST", "/holds/cancel", cancel_hold),
    ("POST", "/books/rate", create_rating),
    ("GET", "/books/top", top_books),
    ("GET", "/fines", list_fines),
    ("POST", "/payments", create_payment),
    ("GET", "/tags", list_tags),
]
