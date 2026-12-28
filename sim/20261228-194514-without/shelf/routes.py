"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models


def book_json(book):
    return {
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "available": not models.is_out(book.id),
        "isbn": book.isbn,
        "tags": list(book.tags),
        "rating": book.rating,
        "ratings": book.ratings,
    }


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
        "lent": loan.lent.isoformat(),
        "due": loan.due.isoformat(),
        "renewals": loan.renewals,
    }


def list_books(body, query):
    available = None
    if "available" in query:
        if query["available"] not in ("yes", "no"):
            return 400, {"error": "available must be yes or no"}
        available = query["available"] == "yes"
    try:
        books = models.select_books(query.get("q"), query.get("sort"), available,
                                    query.get("tag"))
    except ValueError as err:
        return 400, {"error": str(err)}
    if "min_rating" in query:
        try:
            min_rating = int(query["min_rating"])
        except ValueError:
            min_rating = None
        if not models.is_stars(min_rating):
            return 400, {"error": "min_rating must be a number from 1 to %d" % config.MAX_STARS}
        books = [b for b in books if b.rating is not None and b.rating >= min_rating]
    per_page = config.PAGE_SIZE
    if "per_page" in query:
        try:
            per_page = int(query["per_page"])
        except ValueError:
            per_page = 0
        if not 1 <= per_page <= config.MAX_PAGE_SIZE:
            return 400, {"error": "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE}
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * per_page
    return 200, [book_json(b) for b in books[start:start + per_page]]


def list_authors(body, query):
    return 200, [{"author": name, "books": count} for name, count in models.authors()]


def rate_book(body, query):
    body = body or {}
    stars = body.get("stars")
    if not models.is_stars(stars):
        return 400, {"error": "stars must be a number from 1 to %d" % config.MAX_STARS}
    book = models.find_book(body.get("id"))
    if book is None:
        return 404, {"error": "no such book"}
    book.stars.append(stars)
    return 200, book_json(book)


def top_books(body, query):
    return 200, [book_json(b) for b in models.top_books()]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(body.get("title"), body.get("author"),
                               body.get("isbn"), body.get("tags", []))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def update_book(body, query):
    body = body or {}
    book = models.find_book(body.get("id"))
    if book is None:
        return 404, {"error": "no such book"}
    changes = {k: body[k] for k in models.UPDATE_FIELDS if k in body}
    try:
        models.update_book(book, changes)
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(book)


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
    return 200, [book_json(b) for b in models.REMOVED]


def list_tags(body, query):
    return 200, [{"tag": tag, "books": count} for tag, count in models.tag_counts()]


def find_book_by_isbn(body, query):
    book = models.find_isbn(query.get("isbn"))
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def list_members(body, query):
    members = list(models.MEMBERS)
    if "email" in query:
        try:
            email = models.normalize_email(query["email"])
        except ValueError:
            members = []
        else:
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


def suspend_member(body, query):
    body = body or {}
    member_id = body.get("id")
    if member_id is None:
        return 400, {"error": "id is needed"}
    suspended = body.get("suspended")
    if suspended is None:
        suspended = True
    member = models.set_suspended(member_id, bool(suspended))
    if member is None:
        return 404, {"error": "no such member"}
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
    on = body.get("on")
    try:
        lent = None if on is None else models.parse_day(on)
    except ValueError as err:
        return 400, {"error": str(err)}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    first = models.first_hold(book_id)
    if first is not None and first.member_id != member_id:
        return 409, {"error": "the book is on hold for another member"}
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.loan_count(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    loan = models.lend(book_id, member_id, lent)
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
    on = query.get("on")
    try:
        day = None if on is None else models.parse_day(on)
    except ValueError as err:
        return 400, {"error": str(err)}
    answer = []
    for loan, days_late in models.overdue(day):
        item = loan_json(loan)
        item["days_late"] = days_late
        answer.append(item)
    return 200, answer


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    on = body.get("on")
    try:
        day = None if on is None else models.parse_day(on)
    except ValueError as err:
        return 400, {"error": str(err)}
    try:
        loan, fine = models.return_book(book_id, day)
    except LookupError as err:
        return 404, {"error": str(err)}
    answer = loan_json(loan)
    answer["fine"] = fine
    first = models.first_hold(book_id)
    answer["next_member"] = None if first is None else first.member_id
    return 200, answer


def list_log(body, query):
    kind = query.get("kind")
    if kind is not None and kind not in ("books", "members", "loans"):
        return 400, {"error": "kind must be books, members or loans"}
    return 200, [{"number": e.number, "what": e.what} for e in models.list_log(kind)]


def clear_log(body, query):
    return 200, {"cleared": models.clear_log()}
def record_json(record):
    return {
        "book_id": record.book_id,
        "member_id": record.member_id,
        "lent": record.lent.isoformat(),
        "returned": None if record.returned is None else record.returned.isoformat(),
    }


def list_history(body, query):
    filters = {}
    for key in ("member_id", "book_id"):
        if key in query:
            try:
                filters[key] = int(query[key])
            except ValueError:
                return 200, []
    records = models.history(filters.get("member_id"), filters.get("book_id"))
    return 200, [record_json(r) for r in records]


def show_stats(body, query):
    books, members, loans, returns = models.counts()
    popular = []
    for book_id, times in models.popular():
        popular.append({"book_id": book_id, "title": models.find_book(book_id).title, "loans": times})
    return 200, {
        "books": books,
        "members": members,
        "loans": loans,
        "returns": returns,
        "popular": popular,
    }


def hold_json(hold, position):
    return {"book_id": hold.book_id, "member_id": hold.member_id, "position": position}


def list_holds(body, query):
    try:
        book_id = int(query.get("book_id", ""))
    except ValueError:
        return 404, {"error": "no such book"}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    holds = models.holds_of(book_id)
    return 200, [hold_json(h, i) for i, h in enumerate(holds, 1)]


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
    if loan is None and not models.holds_of(book_id):
        return 409, {"error": "the book is available"}
    if loan is not None and loan.member_id == member_id:
        return 409, {"error": "the member has the book"}
    if models.find_hold(book_id, member_id) is not None:
        return 409, {"error": "already on hold"}
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.hold_count(member_id) >= config.MAX_HOLDS:
        return 409, {"error": "the member has too many holds"}
    hold, position = models.add_hold(book_id, member_id)
    return 201, hold_json(hold, position)


def cancel_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    if models.cancel_hold(book_id, member_id) is None:
        return 404, {"error": "no such hold"}
    return 200, {"book_id": book_id, "member_id": member_id}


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
    return 200, [
        {"member_id": m.id, "name": m.name, "owes": m.owes}
        for m in models.fines()
    ]


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("GET", "/tags", list_tags),
    ("POST", "/books/rate", rate_book),
    ("POST", "/books/update", update_book),
    ("POST", "/books/remove", remove_book),
    ("GET", "/books/removed", list_removed_books),
    ("GET", "/books/top", top_books),
    ("GET", "/authors", list_authors),
    ("GET", "/isbn", find_book_by_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/email", set_member_email),
    ("POST", "/members/suspend", suspend_member),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/loans/renew", create_renewal),
    ("GET", "/loans/overdue", list_overdue),
    ("POST", "/returns", create_return),
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
    ("GET", "/history", list_history),
    ("GET", "/stats", show_stats),
    ("GET", "/holds", list_holds),
    ("POST", "/holds", create_hold),
    ("POST", "/holds/cancel", cancel_hold),
    ("POST", "/payments", create_payment),
    ("GET", "/fines", list_fines),
]
