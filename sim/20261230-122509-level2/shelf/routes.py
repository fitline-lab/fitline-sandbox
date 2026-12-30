"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models


def book_json(book):
    rating, count = models.book_rating(book.id)
    return {
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "available": not models.is_out(book.id),
        "isbn": book.isbn,
        "reference": book.reference,
        "damage": book.damage,
        "tags": list(book.tags),
        "rating": rating,
        "ratings": count,
    }


def rated_books():
    """The books that have a rating, as (rating, book) pairs."""
    pairs = []
    for book in models.BOOKS:
        rating, _ = models.book_rating(book.id)
        if rating is not None:
            pairs.append((rating, book))
    return pairs


def member_json(member):
    return {
        "id": member.id,
        "name": member.name,
        "email": member.email,
        "suspended": member.suspended,
        "loans": models.count_loans(member.id),
        "owes": member.owes,
    }


ON_ERROR = "on must be a date, YYYY-MM-DD"


def loan_json(loan):
    return {
        "book_id": loan.book_id,
        "member_id": loan.member_id,
        "lent": loan.lent,
        "due": loan.due,
        "renewals": loan.renewals,
    }


def list_books(body, query):
    text = query.get("q", "")
    sort = query.get("sort")
    if sort is not None and sort not in ("title", "author"):
        return 400, {"error": "sort must be title or author"}
    available = None
    if "available" in query:
        if query["available"] not in ("yes", "no"):
            return 400, {"error": "available must be yes or no"}
        available = query["available"] == "yes"
    size = config.PAGE_SIZE
    if "per_page" in query:
        value = query["per_page"]
        if not value.isdigit() or not 1 <= int(value) <= config.MAX_PAGE_SIZE:
            return 400, {"error": "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE}
        size = int(value)
    books = models.search_books(text, sort, available)
    reference = query.get("reference")
    if reference == "yes":
        books = [book for book in books if book.reference]
    elif reference == "no":
        books = [book for book in books if not book.reference]
    elif reference is not None:
        return 400, {"error": "reference must be yes or no"}
    if "tag" in query:
        tag = query["tag"].strip().lower()
        books = [book for book in books if tag in book.tags]
    if "min_rating" in query:
        minimum = parse_stars(query["min_rating"])
        if minimum is None:
            return 400, {"error": stars_message("min_rating")}
        books = [b for rating, b in rated_books() if rating >= minimum and b in books]
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * size
    return 200, [book_json(b) for b in books[start:start + size]]


def list_authors(body, query):
    return 200, [{"author": name, "books": count} for name, count in models.authors()]


def parse_stars(text):
    """The number of stars in a query value, or None when it is not one
    from 1 to config.MAX_STARS."""
    try:
        stars = int(text)
    except (TypeError, ValueError):
        return None
    if 1 <= stars <= config.MAX_STARS:
        return stars
    return None


def stars_message(name):
    return "%s must be a number from 1 to %d" % (name, config.MAX_STARS)


def rate_book(body, query):
    body = body or {}
    stars = body.get("stars")
    # A JSON number only: a string or a fraction is not a whole number.
    if type(stars) is not int or not 1 <= stars <= config.MAX_STARS:
        return 400, {"error": stars_message("stars")}
    book = models.find_book(body.get("id"))
    if book is None:
        return 404, {"error": "no such book"}
    models.add_rating(book.id, stars)
    return 200, book_json(book)


def top_books(body, query):
    best = sorted(rated_books(), key=lambda pair: (-pair[0], pair[1].id))
    return 200, [book_json(b) for _, b in best[:config.TOP_COUNT]]


def create_book(body, query):
    body = body or {}
    tags = body["tags"] if "tags" in body else []
    try:
        book = models.add_book(body.get("title"), body.get("author"), body.get("isbn"), tags)
    except ValueError as err:
        return 400, {"error": str(err)}
    models.log("added book %d" % book.id)
    return 201, book_json(book)


def list_tags(body, query):
    return 200, [{"tag": tag, "books": number} for tag, number in models.tag_counts()]


def find_by_isbn(body, query):
    isbn = query.get("isbn")
    try:
        isbn = models.normalize_isbn(isbn)
    except ValueError:
        return 404, {"error": "no such book"}
    book = models.find_isbn(isbn)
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
    models.log("added member %d" % member.id)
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
    lent = models.day_or_today(body.get("on"))
    if lent is None:
        return 400, {"error": ON_ERROR}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    if models.find_member(member_id) is None:
        return 404, {"error": "no such member"}
    book = models.find_book(book_id)
    if book.reference:
        return 409, {"error": "the book stays in the library"}
    if book.damage is not None:
        return 409, {"error": "the book is damaged"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    queue = models.holds_on(book_id)
    if queue and queue[0].member_id != member_id:
        return 409, {"error": "the book is on hold for another member"}
    member = models.find_member(member_id)
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.count_loans(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    loan = models.lend(book_id, member_id, lent)
    models.log("lent book %d to member %d" % (book_id, member_id))
    models.end_hold(book_id, member_id)
    return 201, loan_json(loan)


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
    on = models.day_or_today(query.get("on"))
    if on is None:
        return 400, {"error": ON_ERROR}
    answer = []
    for loan, days in models.overdue(on):
        answer.append(dict(loan_json(loan), days_late=days))
    return 200, answer


def hold_json(hold, position):
    return {
        "book_id": hold.book_id,
        "member_id": hold.member_id,
        "position": position,
    }


def list_holds(body, query):
    raw = query.get("book_id")
    if raw is None:
        return 400, {"error": "book_id is needed"}
    try:
        book_id = int(raw)
    except ValueError:
        return 404, {"error": "no such book"}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    queue = models.holds_on(book_id)
    return 200, [hold_json(h, i) for i, h in enumerate(queue, start=1)]


def create_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    book = models.find_book(book_id)
    if book is None:
        return 404, {"error": "no such book"}
    member = models.find_member(member_id)
    if member is None:
        return 404, {"error": "no such member"}
    queue = models.holds_on(book_id)
    loan = models.find_loan(book_id)
    if loan is None and not queue:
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
    return 201, hold_json(hold, len(queue) + 1)


def cancel_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    if models.end_hold(book_id, member_id) is None:
        return 404, {"error": "no such hold"}
    return 200, {"book_id": book_id, "member_id": member_id}


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    returned = models.day_or_today(body.get("on"))
    if returned is None:
        return 400, {"error": ON_ERROR}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    damage = body.get("damage")
    if damage is not None:
        if not isinstance(damage, str):
            return 400, {"error": "damage must be a short text"}
        damage = damage.strip()
        if not 1 <= len(damage) <= config.MAX_DAMAGE_LENGTH:
            return 400, {"error": "damage must be a short text"}
    loan = models.give_back(book_id, returned)
    models.find_book(book_id).damage = damage
    answer = loan_json(loan)
    fine = models.fine_for(loan.due, returned)
    models.find_member(loan.member_id).owes += fine
    answer["fine"] = fine
    models.log("book %d came back" % book_id)
    queue = models.holds_on(book_id)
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
    reference = body.get("reference", True)
    if reference and models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    if reference and not book.reference:
        if len(models.REFERENCE_BOOKS) >= config.MAX_REFERENCE_BOOKS:
            return 409, {"error": "too many reference books"}
    models.set_reference(book, bool(reference))
    return 200, book_json(book)

def update_book(body, query):
    body = body or {}
    book = models.find_book(body.get("id"))
    if book is None:
        return 404, {"error": "no such book"}
    changes = {key: body[key] for key in ("title", "author", "tags") if key in body}
    try:
        models.update_book(book, changes)
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(book)


def remove_book(body, query):
    body = body or {}
    book = models.find_book(body.get("id"))
    if book is None:
        return 404, {"error": "no such book"}
    try:
        models.remove_book(book)
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, book_json(book)


def list_removed(body, query):
    return 200, [book_json(b) for b in reversed(models.REMOVED_BOOKS)]


def list_damaged(body, query):
    return 200, [book_json(b) for b in models.BOOKS if b.damage is not None]


def list_log(body, query):
    kind = query.get("kind")
    if kind not in (None, "books", "members", "loans"):
        return 400, {"error": "kind must be books, members or loans"}
    entries = list(reversed(models.LOG))
    if kind == "books":
        entries = [e for e in entries if e.what.startswith("added book")]
    elif kind == "members":
        entries = [e for e in entries if e.what.startswith("added member")]
    elif kind == "loans":
        entries = [e for e in entries if e.what.startswith("lent book") or e.what.startswith("book ")]
    return 200, [{"number": e.number, "what": e.what} for e in entries]


def clear_log(body, query):
    return 200, {"cleared": models.clear_log()}


def history_entry_json(entry):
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
            try:
                filters[key] = int(query[key])
            except ValueError:
                return 200, []  # no id is not a number, so no loan has it
    return 200, [history_entry_json(e) for e in models.history(**filters)]


def show_stats(body, query):
    return 200, {
        "books": len(models.BOOKS),
        "members": len(models.MEMBERS),
        "loans": len(models.LOANS),
        "returns": models.count_returns(),
        "popular": [
            {"book_id": book.id, "title": book.title, "loans": number}
            for book, number in models.popular_books()
        ],
    }


def repair_book(body, query):
    book_id = (body or {}).get("id")
    book = models.find_book(book_id)
    if book is None:
        return 404, {"error": "no such book"}
    if book.damage is None:
        return 409, {"error": "the book is not damaged"}
    book.damage = None
    return 200, book_json(book)


def list_fines(body, query):
    return 200, [
        {"member_id": m.id, "name": m.name, "owes": m.owes}
        for m in models.members_owing()
    ]


def create_payment(body, query):
    body = body or {}
    member = models.find_member(body.get("member_id"))
    if member is None:
        return 404, {"error": "no such member"}
    try:
        models.take_payment(member, body.get("amount"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, member_json(member)


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("GET", "/books/damaged", list_damaged),
    ("POST", "/books", create_book),
    ("GET", "/authors", list_authors),
    ("POST", "/books/rate", rate_book),
    ("GET", "/books/top", top_books),
    ("GET", "/tags", list_tags),
    ("POST", "/books/repair", repair_book),
    ("GET", "/isbn", find_by_isbn),
    ("POST", "/books/reference", set_book_reference),
    ("POST", "/books/update", update_book),
    ("POST", "/books/remove", remove_book),
    ("GET", "/books/removed", list_removed),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/email", set_member_email),
    ("POST", "/members/suspend", suspend_member),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/loans/renew", create_renewal),
    ("GET", "/loans/overdue", list_overdue),
    ("POST", "/returns", create_return),
    ("GET", "/fines", list_fines),
    ("POST", "/payments", create_payment),
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
    ("GET", "/holds", list_holds),
    ("POST", "/holds", create_hold),
    ("POST", "/holds/cancel", cancel_hold),
    ("GET", "/history", list_history),
    ("GET", "/stats", show_stats),
]
