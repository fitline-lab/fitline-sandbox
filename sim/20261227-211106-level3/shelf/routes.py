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
        "reference": book.reference,
        "isbn": book.isbn,
        "tags": list(book.tags),
        "rating": models.book_rating(book),
        "ratings": models.rating_count(book),
        "available": not models.is_out(book.id),
    }


def member_json(member):
    return {
        "id": member.id,
        "name": member.name,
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


def page_size(query):
    """The per_page value, config.PAGE_SIZE when it is not in the query.

    Return None when it is not a number from 1 to config.MAX_PAGE_SIZE.
    """
    if "per_page" not in query:
        return config.PAGE_SIZE
    try:
        number = int(query["per_page"])
    except ValueError:
        return None
    if 1 <= number <= config.MAX_PAGE_SIZE:
        return number
    return None


def list_books(body, query):
    try:
        books = models.select_books(query.get("q"), query.get("sort"), query.get("available"))
    except ValueError as err:
        return 400, {"error": str(err)}
    if query.get("tag") is not None:
        tag = query["tag"].strip().lower()
        books = [b for b in books if tag in b.tags]
    if "min_rating" in query:
        try:
            minimum = int(query["min_rating"])
        except ValueError:
            minimum = None
        if minimum is None or not models.stars_ok(minimum):
            message = "min_rating must be a number from 1 to %d" % config.MAX_STARS
            return 400, {"error": message}
        books = [b for b in books
                 if models.book_rating(b) is not None and models.book_rating(b) >= minimum]
    reference = query.get("reference")
    if reference is not None:
        if reference not in ("yes", "no"):
            return 400, {"error": "reference must be yes or no"}
        books = [b for b in books if b.reference == (reference == "yes")]
    size = page_size(query)
    if size is None:
        return 400, {"error": "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE}
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * size
    return 200, [book_json(b) for b in books[start:start + size]]


def list_authors(body, query):
    return 200, [{"author": name, "books": count} for name, count in models.authors()]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(body.get("title"), body.get("author"),
                               isbn=body.get("isbn"), tags=body.get("tags"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def list_tags(body, query):
    return 200, [{"tag": tag, "books": n} for tag, n in models.tag_counts()]


def rate_book(body, query):
    body = body or {}
    book_id, stars = body.get("id"), body.get("stars")
    if not models.stars_ok(stars):
        return 400, {"error": "stars must be a number from 1 to %d" % config.MAX_STARS}
    book = models.find_book(book_id) if type(book_id) is int else None
    if book is None:
        return 404, {"error": "no such book"}
    models.rate_book(book_id, stars)
    return 200, book_json(book)


def top_books(body, query):
    rated = []
    for book in models.BOOKS:
        rating = models.book_rating(book)
        if rating is not None:
            rated.append((rating, book))
    rated.sort(key=lambda pair: (-pair[0], pair[1].id))
    return 200, [book_json(book) for _, book in rated[:config.TOP_COUNT]]


def find_isbn(body, query):
    book = models.find_book_by_isbn(query.get("isbn"))
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def list_members(body, query):
    members = list(models.MEMBERS)
    if query.get("suspended") == "yes":
        members = [m for m in members if m.suspended]
    return 200, [member_json(m) for m in members]


def suspend_member(body, query):
    body = body or {}
    member_id = body.get("id")
    if member_id is None:
        return 400, {"error": "id is needed"}
    member = models.set_suspended(member_id, bool(body.get("suspended", True)))
    if member is None:
        return 404, {"error": "no such member"}
    return 200, member_json(member)


def create_member(body, query):
    body = body or {}
    try:
        member = models.add_member(body.get("name"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, member_json(member)


def list_loans(body, query):
    return 200, [loan_json(l) for l in models.LOANS]


def create_loan(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    if models.find_member(member_id) is None:
        return 404, {"error": "no such member"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    queue = models.holds_of(book_id)
    if queue and queue[0].member_id != member_id:
        return 409, {"error": "the book is on hold for another member"}
    if models.find_book(book_id).reference:
        return 409, {"error": "the book stays in the library"}
    if models.find_member(member_id).suspended:
        return 409, {"error": "the member is suspended"}
    if models.loan_count(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    on = body.get("on")
    try:
        lent = None if on is None else models.parse_date(on)
    except ValueError as err:
        return 400, {"error": str(err)}
    loan = models.lend(book_id, member_id, lent)
    models.remove_hold(book_id, member_id)
    return 201, loan_json(loan)


def hold_json(hold):
    return {
        "book_id": hold.book_id,
        "member_id": hold.member_id,
        "position": models.hold_position(hold.book_id, hold.member_id),
    }


def list_holds(body, query):
    book_id = query.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    try:
        book_id = int(book_id)
    except ValueError:
        return 404, {"error": "no such book"}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    return 200, [hold_json(h) for h in models.holds_of(book_id)]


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
    hold = models.add_hold(book_id, member_id)
    return 201, hold_json(hold)


def cancel_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    if models.remove_hold(book_id, member_id) is None:
        return 404, {"error": "no such hold"}
    return 200, {"book_id": book_id, "member_id": member_id}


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
    try:
        models.set_reference(book, reference)
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, book_json(book)


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    on = body.get("on")
    try:
        day = None if on is None else models.parse_date(on)
    except ValueError as err:
        return 400, {"error": str(err)}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    loan = models.give_back(book_id, day)
    answer = loan_json(loan)
    queue = models.holds_of(book_id)
    answer["next_member"] = queue[0].member_id if queue else None
    return 200, answer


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
    for loan, days_late in models.overdue(on):
        item = loan_json(loan)
        item["days_late"] = days_late
        answer.append(item)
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
    return 200, [history_json(r) for r in models.history(**filters)]


def get_stats(body, query):
    popular = []
    for book_id, count in models.popular():
        popular.append({"book_id": book_id, "title": models.find_book(book_id).title,
                        "loans": count})
    return 200, {
        "books": len(models.BOOKS),
        "members": len(models.MEMBERS),
        "loans": len(models.LOANS),
        "returns": models.returns_count(),
        "popular": popular,
    }


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("GET", "/tags", list_tags),
    ("POST", "/books/rate", rate_book),
    ("GET", "/books/top", top_books),
    ("GET", "/authors", list_authors),
    ("POST", "/books/reference", set_book_reference),
    ("GET", "/isbn", find_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/suspend", suspend_member),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/loans/renew", create_renewal),
    ("GET", "/loans/overdue", list_overdue),
    ("POST", "/returns", create_return),
    ("GET", "/history", list_history),
    ("GET", "/stats", get_stats),
    ("GET", "/holds", list_holds),
    ("POST", "/holds", create_hold),
    ("POST", "/holds/cancel", cancel_hold),
]
