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
        "available": not models.is_out(book.id),
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "reference": book.reference,
        "isbn": book.isbn,
        "tags": list(book.tags),
    }


def page_size(query):
    """The page size asked for by per_page, or config.PAGE_SIZE. Raise ValueError if bad."""
    if "per_page" not in query:
        return config.PAGE_SIZE
    try:
        size = int(query["per_page"])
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
    try:
        size = page_size(query)
        books = models.search_books(query.get("q"), query.get("sort"), query.get("available"))
    except ValueError as err:
        return 400, {"error": str(err)}
    if "tag" in query:
        books = models.filter_tag(books, query["tag"])
    reference = query.get("reference")
    if reference is not None:
        if reference not in ("yes", "no"):
            return 400, {"error": "reference must be yes or no"}
        books = [b for b in books if b.reference == (reference == "yes")]
    page = max(int(query.get("page", "1")), 1)
    if "min_rating" in query:
        try:
            least = int(query["min_rating"])
        except ValueError:
            least = None
        if not models.is_stars(least):
            message = "min_rating must be a number from 1 to %d" % config.MAX_STARS
            return 400, {"error": message}
        books = [b for b in books if models.rating_of(b.id)[0] is not None
                 and models.rating_of(b.id)[0] >= least]
    start = (page - 1) * size
    return 200, [book_json(b) for b in books[start:start + size]]


def list_authors(body, query):
    return 200, [{"author": a, "books": n} for a, n in models.authors()]


def rate_book(body, query):
    body = body or {}
    book_id, stars = body.get("id"), body.get("stars")
    if not models.is_stars(stars):
        return 400, {"error": "stars must be a number from 1 to %d" % config.MAX_STARS}
    book = models.find_book(book_id)
    if book is None:
        return 404, {"error": "no such book"}
    models.add_rating(book.id, stars)
    return 200, book_json(book)


def top_books(body, query):
    return 200, [book_json(b) for b in models.top_books()]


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
            body.get("title"), body.get("author"), body.get("isbn"), tags=body.get("tags", [])
        )
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def list_tags(body, query):
    return 200, [{"tag": tag, "books": n} for tag, n in models.tag_counts()]


def find_isbn(body, query):
    book = models.find_book_by_isbn(query.get("isbn", ""))
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def list_members(body, query):
    members = list(models.MEMBERS)
    if "email" in query:
        email = models.normalize_email(query["email"])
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
        member = models.set_member_email(member, body.get("email"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, member_json(member)

def create_suspend(body, query):
    body = body or {}
    member_id = body.get("id")
    if member_id is None:
        return 400, {"error": "id is needed"}
    suspended = body.get("suspended")
    suspended = True if suspended is None else bool(suspended)
    member = models.set_suspended(member_id, suspended)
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
    on = body.get("on")
    try:
        lent = models.parse_date(on) if on is not None else None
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
    queue = models.holds_of(book_id)
    if queue and queue[0].member_id != member_id:
        return 409, {"error": "the book is on hold for another member"}
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.count_loans(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    loan = models.lend(book_id, member_id, lent)
    models.remove_hold(book_id, member_id)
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
        on = models.parse_date(on) if on is not None else None
    except ValueError as err:
        return 400, {"error": str(err)}
    answer = []
    for loan, days_late in models.overdue_loans(on):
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
        on = models.parse_date(on) if on is not None else None
    except ValueError as err:
        return 400, {"error": str(err)}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    loan, fine = models.return_book(book_id, on)
    answer = loan_json(loan)
    answer["fine"] = fine
    queue = models.holds_of(book_id)
    answer["next_member"] = queue[0].member_id if queue else None
    return 200, answer


def hold_json(hold, position):
    return {
        "book_id": hold.book_id,
        "member_id": hold.member_id,
        "position": position,
    }


def list_holds(body, query):
    book_id = to_int(query.get("book_id"))
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    queue = models.holds_of(book_id)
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
    if loan is None and not models.holds_of(book_id):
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
    position = len(models.holds_of(book_id))
    return 201, hold_json(models.find_hold(book_id, member_id), position)


def cancel_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    if models.remove_hold(book_id, member_id) is None:
        return 404, {"error": "no such hold"}
    return 200, {"book_id": book_id, "member_id": member_id}


def to_int(value):
    """A number from a query string, or None when it is not one."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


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
                 for m in models.fines()]


def set_reference(body, query):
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


def book_id_of(body):
    """The book found by the body's id: (book, None), or (None, error answer)."""
    book_id = body.get("id")
    if book_id is None:
        return None, (400, {"error": "id is needed"})
    book = models.find_book(book_id)
    if book is None:
        return None, (404, {"error": "no such book"})
    return book, None


def update_book(body, query):
    body = body or {}
    book, failed = book_id_of(body)
    if failed:
        return failed
    changes = {name: body[name] for name in ("title", "author", "tags") if name in body}
    try:
        models.update_book(book, **changes)
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(book)


def remove_book(body, query):
    body = body or {}
    book, failed = book_id_of(body)
    if failed:
        return failed
    try:
        models.remove_book(book)
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, book_json(book)


def list_removed(body, query):
    return 200, [book_json(b) for b in models.removed_books()]


def history_json(entry):
    return {
        "book_id": entry.book_id,
        "member_id": entry.member_id,
        "lent": entry.lent.isoformat(),
        "returned": entry.returned.isoformat() if entry.returned is not None else None,
    }


def list_history(body, query):
    filters = {}
    for name in ("member_id", "book_id"):
        if name in query:
            try:
                filters[name] = int(query[name])
            except ValueError:
                return 400, {"error": "%s must be a number" % name}
    return 200, [history_json(e) for e in models.history(**filters)]


def show_stats(body, query):
    answer = models.library_counts()
    answer["popular"] = [
        {"book_id": book_id, "title": models.book_title(book_id), "loans": loans}
        for book_id, loans in models.popular_books()
    ]
    return 200, answer


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("GET", "/tags", list_tags),
    ("GET", "/isbn", find_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/books/rate", rate_book),
    ("GET", "/books/top", top_books),
    ("POST", "/members/email", set_member_email),
    ("POST", "/members/suspend", create_suspend),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/loans/renew", create_renewal),
    ("GET", "/loans/overdue", list_overdue),
    ("GET", "/authors", list_authors),
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
    ("POST", "/returns", create_return),
    ("GET", "/holds", list_holds),
    ("POST", "/holds", create_hold),
    ("POST", "/holds/cancel", cancel_hold),
    ("POST", "/payments", create_payment),
    ("GET", "/fines", list_fines),
    ("POST", "/books/reference", set_reference),
    ("POST", "/books/update", update_book),
    ("POST", "/books/remove", remove_book),
    ("GET", "/books/removed", list_removed),
    ("GET", "/history", list_history),
    ("GET", "/stats", show_stats),
]
