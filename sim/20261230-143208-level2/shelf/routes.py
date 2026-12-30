"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models


def book_json(book):
    rating, ratings = models.rating_stats(book.id)
    data = {
        "available": models.find_loan(book.id) is None,
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "isbn": book.isbn,
        "damage": book.damage,
    }
    data.update({
        "reference": book.reference,
        "tags": list(book.tags),
        "rating": rating,
        "ratings": ratings,
    })
    return data


def member_json(member):
    return {
        "id": member.id,
        "name": member.name,
        "email": member.email,
        "suspended": member.suspended,
        "loans": models.loan_count(member.id),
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


def parse_min_rating(text):
    """The min_rating query value as a whole number, or ValueError."""
    try:
        value = int(text)
    except ValueError:
        value = None
    if value is None or not 1 <= value <= config.MAX_STARS:
        raise ValueError("min_rating must be a number from 1 to %d" % config.MAX_STARS)
    return value


def list_books(body, query):
    try:
        per_page = int(query.get("per_page", config.PAGE_SIZE))
        if not 1 <= per_page <= config.MAX_PAGE_SIZE:
            raise ValueError
    except ValueError:
        return 400, {"error": "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE}
    try:
        available = query.get("available")
        if available is not None:
            if available not in ("yes", "no"):
                raise ValueError("available must be yes or no")
            available = available == "yes"
        books = models.find_books(
            text=query.get("q"),
            sort=query.get("sort"),
            available=available,
        )
        if "min_rating" in query:
            minimum = parse_min_rating(query["min_rating"])
            kept = []
            for book in books:
                rating, _ = models.rating_stats(book.id)
                if rating is not None and rating >= minimum:
                    kept.append(book)
            books = kept
    except ValueError as err:
        return 400, {"error": str(err)}
    if query.get("tag"):
        books = [book for book in books if models.has_tag(book, query["tag"])]
    reference = query.get("reference")
    if reference not in (None, "yes", "no"):
        return 400, {"error": "reference must be yes or no"}
    if reference == "yes":
        books = [book for book in books if book.reference]
    elif reference == "no":
        books = [book for book in books if not book.reference]
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * per_page
    return 200, [book_json(b) for b in books[start:start + per_page]]


def log_json(entry):
    return {"number": entry.number, "what": entry.what}


def list_log(body, query):
    try:
        entries = models.log_entries(query.get("kind"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, [log_json(e) for e in entries]


def clear_log(body, query):
    return 200, {"cleared": models.clear_log()}
def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(
            body.get("title"), body.get("author"), body.get("isbn"),
            body.get("tags", [])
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


def top_books(body, query):
    return 200, [book_json(b) for b in models.top_books()]


def update_book(body, query):
    body = body or {}
    book_id = body.get("id")
    if book_id is None:
        return 400, {"error": "id is needed"}
    changes = {key: body[key] for key in ("title", "author", "tags") if key in body}
    try:
        book = models.update_book(book_id, changes)
    except ValueError as err:
        return 400, {"error": str(err)}
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def remove_book(body, query):
    body = body or {}
    book_id = body.get("id")
    if book_id is None:
        return 400, {"error": "id is needed"}
    try:
        book = models.remove_book(book_id)
    except ValueError as err:
        return 409, {"error": str(err)}
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def list_removed_books(body, query):
    return 200, [book_json(b) for b in models.removed_books()]


def list_tags(body, query):
    return 200, [{"tag": tag, "books": count} for tag, count in models.tag_counts()]


def list_authors(body, query):
    return 200, [{"author": name, "books": count} for name, count in models.authors()]


def find_book_by_isbn(body, query):
    isbn = query.get("isbn")
    try:
        isbn = models.normalize_isbn(isbn)
    except ValueError:
        return 404, {"error": "no such book"}
    book = next((b for b in models.BOOKS if b.isbn == isbn), None)
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def set_book_reference(body, query):
    body = body or {}
    try:
        book = models.set_reference(body.get("id"), body.get("reference", True))
    except ValueError as err:
        message = str(err)
        status = 409 if message in ("the book is out", "too many reference books") else (
            404 if message == "no such book" else 400
        )
        return status, {"error": message}
    return 200, book_json(book)
def list_members(body, query):
    members = list(models.MEMBERS)
    if "email" in query:
        try:
            member = models.find_member_by_email(query["email"])
        except ValueError:
            member = None
        members = [member] if member is not None else []
    if query.get("suspended") == "yes":
        members = [member for member in members if member.suspended]
    if "email" in query:
        try:
            member = models.find_member_by_email(query["email"])
        except ValueError:
            member = None
        members = [member] if member is not None else []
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
        member = models.set_member_email(member, body.get("email"))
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
    member = models.find_member(member_id)
    if member is None:
        return 404, {"error": "no such member"}
    book = models.find_book(book_id)
    if book.reference:
        return 409, {"error": "the book stays in the library"}
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.loan_count(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    on = body.get("on")
    if on is None:
        on = models.today()
    else:
        try:
            on = models.parse_date(on)
        except ValueError as err:
            return 400, {"error": str(err)}
    queue = models.holds_for(book_id)
    if queue and queue[0].member_id != member_id:
        return 409, {"error": "the book is on hold for another member"}
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.loan_count(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    book = models.find_book(book_id)
    if book.damage is not None:
        return 409, {"error": "the book is damaged"}
    loan = models.lend(book_id, member_id, on)
    models.cancel_hold(book_id, member_id)  # a hold ends when its member borrows
    return 201, loan_json(loan)


def list_holds(body, query):
    try:
        book_id = int(query.get("book_id", ""))
    except ValueError:
        return 404, {"error": "no such book"}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    queue = models.holds_for(book_id)
    return 200, [
        {"book_id": h.book_id, "member_id": h.member_id, "position": i + 1}
        for i, h in enumerate(queue)
    ]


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
    if models.hold_count(member_id) >= config.MAX_HOLDS:
        return 409, {"error": "the member has too many holds"}
    position = models.place_hold(book_id, member_id)
    return 201, {"book_id": book_id, "member_id": member_id, "position": position}


def cancel_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    if models.cancel_hold(book_id, member_id) is None:
        return 404, {"error": "no such hold"}
    return 200, {"book_id": book_id, "member_id": member_id}


def suspend_member(body, query):
    body = body or {}
    member_id = body.get("id")
    if member_id is None:
        return 400, {"error": "id is needed"}
    flag = body.get("suspended", True)
    member = models.suspend(member_id, True if flag is None else bool(flag))
    if member is None:
        return 404, {"error": "no such member"}
    return 200, member_json(member)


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
    damage = body.get("damage")
    if damage is not None:
        if not isinstance(damage, str):
            return 400, {"error": "damage must be a short text"}
        damage = damage.strip()
        if not 1 <= len(damage) <= config.MAX_DAMAGE_LENGTH:
            return 400, {"error": "damage must be a short text"}
    if on is None:
        on = models.today()
    loan = models.find_loan(book_id)
    fine = models.fine_for(loan, on)
    models.give_back(book_id, damage, on)
    member = models.find_member(loan.member_id)
    if member is not None:
        member.owes += fine
    answer = dict(loan_json(loan), fine=fine)
    queue = models.holds_for(book_id)
    answer["next_member"] = queue[0].member_id if queue else None
    return 200, answer


def repair_book(body, query):
    book_id = (body or {}).get("id")
    try:
        book = models.repair(book_id)
    except LookupError as err:
        return 404, {"error": str(err)}
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, book_json(book)


def list_damaged(body, query):
    return 200, [book_json(b) for b in models.BOOKS if b.damage is not None]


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


def list_fines(body, query):
    return 200, [
        {"member_id": m.id, "name": m.name, "owes": m.owes} for m in models.fines()
    ]

def history_json(loan):
    return {
        "book_id": loan.book_id,
        "member_id": loan.member_id,
        "lent": loan.lent,
        "returned": loan.returned or None,
    }


def list_history(body, query):
    filters = {}
    for name in ("member_id", "book_id"):
        if name in query:
            try:
                filters[name] = int(query[name])
            except ValueError:
                return 200, []  # no id is not a number, so no loan has it
    loans = models.history(**filters)
    return 200, [history_json(l) for l in loans]


def stats(body, query):
    popular = [
        {"book_id": book.id, "title": book.title, "loans": count}
        for book, count in models.popular_books()
    ]
    return 200, {
        "books": len(models.BOOKS),
        "members": len(models.MEMBERS),
        "loans": len(models.LOANS),
        "returns": models.returns_count(),
        "popular": popular,
    }


def create_renew(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    try:
        loan = models.renew(book_id)
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, loan_json(loan)


def list_overdue(body, query):
    try:
        on = models.today() if query.get("on") is None else models.parse_date(query["on"])
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, [dict(loan_json(loan), days_late=days_late)
                 for loan, days_late in models.overdue(on)]


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("GET", "/books/damaged", list_damaged),
    ("POST", "/books/repair", repair_book),
    ("POST", "/books/rate", rate_book),
    ("GET", "/books/top", top_books),
    ("POST", "/books/reference", set_book_reference),
    ("POST", "/books/update", update_book),
    ("POST", "/books/remove", remove_book),
    ("GET", "/books/removed", list_removed_books),
    ("GET", "/tags", list_tags),
    ("GET", "/isbn", find_book_by_isbn),
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/email", set_member_email),
    ("POST", "/members/suspend", suspend_member),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("GET", "/holds", list_holds),
    ("POST", "/holds", create_hold),
    ("POST", "/holds/cancel", cancel_hold),
    ("POST", "/returns", create_return),
    ("POST", "/loans/renew", create_renew),
    ("GET", "/loans/overdue", list_overdue),
    ("GET", "/authors", list_authors),
    ("POST", "/payments", create_payment),
    ("GET", "/fines", list_fines),
    ("GET", "/history", list_history),
    ("GET", "/stats", stats),
]
