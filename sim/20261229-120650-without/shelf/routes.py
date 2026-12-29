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
        "reference": book.reference,
        "available": not models.is_out(book.id),
        "tags": list(book.tags),
        "isbn": book.isbn,
        "rating": rating,
        "ratings": count,
        "damage": book.damage,
    }


def member_json(member):
    return {
        "id": member.id,
        "name": member.name,
        "email": member.email,
        "suspended": member.suspended,
        "loans": models.loans_of(member.id),
    }


def loan_json(loan):
    return {
        "book_id": loan.book_id,
        "member_id": loan.member_id,
        "lent": loan.lent,
        "due": loan.due,
        "renewals": loan.renewals,
    }


def page_size(query):
    """The per_page value, or config.PAGE_SIZE. Raises ValueError when out of range."""
    text = query.get("per_page")
    if text is None:
        return config.PAGE_SIZE
    try:
        size = int(text)
    except ValueError:
        size = 0
    if not 1 <= size <= config.MAX_PAGE_SIZE:
        raise ValueError("per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE)
    return size


def list_books(body, query):
    try:
        books = models.search_books(query.get("q"), query.get("sort"), query.get("available"))
        size = page_size(query)
    except ValueError as err:
        return 400, {"error": str(err)}
    reference = query.get("reference")
    if reference not in (None, "yes", "no"):
        return 400, {"error": "reference must be yes or no"}
    if reference == "yes":
        books = [book for book in books if book.reference]
    elif reference == "no":
        books = [book for book in books if not book.reference]
    if "min_rating" in query:
        try:
            minimum = int(query["min_rating"])
        except ValueError:
            minimum = None
        if not models.valid_stars(minimum):
            message = "min_rating must be a number from 1 to %d" % config.MAX_STARS
            return 400, {"error": message}
        rated = [(b, models.rating_of(b.id)[0]) for b in books]
        books = [b for b, rating in rated if rating is not None and rating >= minimum]
    if "tag" in query:
        tag = query["tag"].strip().lower()
        books = [b for b in books if tag in b.tags]
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * size
    return 200, [book_json(b) for b in books[start:start + size]]


def list_authors(body, query):
    return 200, [{"author": author, "books": count} for author, count in models.authors()]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(
            body.get("title"), body.get("author"), body.get("isbn"),
            tags=body.get("tags"),
        )
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def rate_book(body, query):
    body = body or {}
    try:
        book = models.rate_book(body.get("id"), body.get("stars"))
    except LookupError as err:
        return 404, {"error": str(err)}
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(book)


def update_book(body, query):
    body = body or {}
    book_id = body.get("id")
    if book_id is None:
        return 400, {"error": "id is needed"}
    book = models.find_book(book_id)
    if book is None:
        return 404, {"error": "no such book"}
    fields = {key: body[key] for key in ("title", "author", "tags") if key in body}
    if not fields:
        return 400, {"error": "nothing to change"}
    try:
        models.update_book(book, fields)
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(book)


def top_books(body, query):
    return 200, [book_json(b) for b in models.top_books()]


def remove_book(body, query):
    body = body or {}
    book = models.find_book(body.get("id"))
    if book is None:
        return 404, {"error": "no such book"}
    if models.is_out(book.id):
        return 409, {"error": "the book is out"}
    models.remove_book(book)
    return 200, book_json(book)


def list_removed(body, query):
    return 200, [book_json(b) for b in models.REMOVED]


def list_tags(body, query):
    return 200, [{"tag": tag, "books": count} for tag, count in models.tag_counts()]


def find_isbn(body, query):
    book = models.find_book_by_isbn(query.get("isbn", ""))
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


def suspend_member(body, query):
    body = body or {}
    member_id = body.get("id")
    if member_id is None:
        return 400, {"error": "id is needed"}
    suspended = body.get("suspended")
    if suspended is None:
        suspended = True
    member = models.set_suspended(member_id, suspended)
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
    on = body.get("on")
    if on is not None:
        try:
            models.parse_day(on)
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
    book = models.find_book(book_id)
    if book.damage is not None:
        return 409, {"error": "the book is damaged"}
    queue = models.holds_of_book(book_id)
    if queue and queue[0].member_id != member_id:
        return 409, {"error": "the book is on hold for another member"}
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.loans_of(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    loan = models.lend(book_id, member_id, on)
    return 201, loan_json(loan)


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
    on = query.get("on", models.today_text())
    try:
        models.parse_day(on)
    except ValueError as err:
        return 400, {"error": str(err)}
    answer = []
    for loan, days in models.overdue(on):
        item = loan_json(loan)
        item["days_late"] = days
        answer.append(item)
    return 200, answer


def list_damaged(body, query):
    return 200, [book_json(b) for b in models.BOOKS if b.damage is not None]


def repair_book(body, query):
    book = models.find_book((body or {}).get("id"))
    if book is None:
        return 404, {"error": "no such book"}
    if book.damage is None:
        return 409, {"error": "the book is not damaged"}
    models.repair(book)
    return 200, book_json(book)


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    on = body.get("on")
    if on is None:
        on = models.today_text()
    else:
        try:
            models.parse_day(on)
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
    models.find_book(book_id).damage = damage
    answer = loan_json(loan)
    queue = models.holds_of_book(book_id)
    answer["next_member"] = queue[0].member_id if queue else None
    return 200, answer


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
def history_json(loan):
    return {
        "book_id": loan.book_id,
        "member_id": loan.member_id,
        "lent": loan.lent,
        "returned": loan.returned,
    }


def _number_query(query, key):
    """The number in query[key], or None when the key is not there. Raises ValueError when it is not a number."""
    if key not in query:
        return None
    return int(query[key])


def list_history(body, query):
    try:
        member_id = _number_query(query, "member_id")
        book_id = _number_query(query, "book_id")
    except ValueError:
        return 400, {"error": "member_id and book_id must be numbers"}
    entries = models.history(member_id, book_id)
    return 200, [history_json(l) for l in entries]


def stats(body, query):
    popular = [
        {"book_id": book_id, "title": models.title_of(book_id), "loans": count}
        for book_id, count in models.popular()
    ]
    return 200, {
        "books": len(models.BOOKS),
        "members": len(models.MEMBERS),
        "loans": len(models.LOANS),
        "returns": models.returns_count(),
        "popular": popular,
    }


def list_log(body, query):
    try:
        entries = models.log_entries(query.get("kind"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, [{"number": e.number, "what": e.what} for e in entries]


def clear_log(body, query):
    return 200, {"cleared": models.clear_log()}


def hold_json(hold, position):
    return {
        "book_id": hold.book_id,
        "member_id": hold.member_id,
        "position": position,
    }


def list_holds(body, query):
    try:
        book_id = int(query.get("book_id", ""))
    except ValueError:
        book_id = None
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    queue = models.holds_of_book(book_id)
    return 200, [hold_json(h, i) for i, h in enumerate(queue, 1)]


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
    if loan is None and not models.holds_of_book(book_id):
        return 409, {"error": "the book is available"}
    if loan is not None and loan.member_id == member_id:
        return 409, {"error": "the member has the book"}
    if models.find_hold(book_id, member_id) is not None:
        return 409, {"error": "already on hold"}
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.holds_of_member(member_id) >= config.MAX_HOLDS:
        return 409, {"error": "the member has too many holds"}
    hold = models.add_hold(book_id, member_id)
    position = len(models.holds_of_book(book_id))
    return 201, hold_json(hold, position)


def cancel_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    if models.remove_hold(book_id, member_id) is None:
        return 404, {"error": "no such hold"}
    return 200, {"book_id": book_id, "member_id": member_id}


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("POST", "/books/rate", rate_book),
    ("GET", "/books/top", top_books),
    ("POST", "/books/update", update_book),
    ("POST", "/books/remove", remove_book),
    ("GET", "/books/removed", list_removed),
    ("GET", "/authors", list_authors),
    ("POST", "/books/reference", set_book_reference),
    ("GET", "/tags", list_tags),
    ("GET", "/isbn", find_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/email", update_member_email),
    ("POST", "/members/suspend", suspend_member),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("GET", "/loans/overdue", list_overdue),
    ("POST", "/loans/renew", renew_loan),
    ("POST", "/returns", create_return),
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
    ("GET", "/books/damaged", list_damaged),
    ("POST", "/books/repair", repair_book),
    ("GET", "/holds", list_holds),
    ("POST", "/holds", create_hold),
    ("POST", "/holds/cancel", cancel_hold),
    ("GET", "/history", list_history),
    ("GET", "/stats", stats),
]
