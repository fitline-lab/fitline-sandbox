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
        "available": not models.is_out(book.id),
        "isbn": book.isbn,
        "tags": list(book.tags),
        "rating": models.rating_of(book.id)[0],
        "ratings": models.rating_of(book.id)[1],
    }


def member_json(member):
    return {
        "id": member.id,
        "name": member.name,
        "email": member.email,
        "suspended": models.is_suspended(member.id),
        "loans": models.count_loans(member.id),
        "owes": models.owed(member.id),
    }


def loan_json(loan):
    return {
        "book_id": loan.book_id,
        "member_id": loan.member_id,
        "lent": loan.lent.isoformat(),
        "due": loan.due.isoformat(),
        "renewals": loan.renewals,
        "returned": loan.returned.isoformat() if loan.returned else None,
    }


def hold_json(hold):
    return {
        "book_id": hold.book_id,
        "member_id": hold.member_id,
        "position": models.hold_position(hold),
    }


def to_int(value):
    """The value as an int, or None when it is not a number."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def list_books(body, query):
    sort = query.get("sort")
    if sort is not None and sort not in ("title", "author"):
        return 400, {"error": "sort must be title or author"}
    available = query.get("available")
    if available is not None:
        if available not in ("yes", "no"):
            return 400, {"error": "available must be yes or no"}
        available = available == "yes"
    per_page = config.PAGE_SIZE
    if "per_page" in query:
        try:
            per_page = int(query["per_page"])
        except ValueError:
            per_page = 0
        if not 1 <= per_page <= config.MAX_PAGE_SIZE:
            return 400, {"error": "per_page must be a number from 1 to %d"
                                  % config.MAX_PAGE_SIZE}
    books = models.select_books(text=query.get("q"), sort=sort, available=available)
    if "min_rating" in query:
        try:
            minimum = int(query["min_rating"])
        except (TypeError, ValueError):
            minimum = 0
        if not 1 <= minimum <= config.MAX_STARS:
            return 400, {"error": "min_rating must be a number from 1 to %d" % config.MAX_STARS}
        books = [b for b in books if models.rating_of(b.id)[0] is not None and models.rating_of(b.id)[0] >= minimum]
    if "reference" in query:
        if query["reference"] not in ("yes", "no"):
            return 400, {"error": "reference must be yes or no"}
        wanted = query["reference"] == "yes"
        books = [book for book in books if book.reference == wanted]
    if query.get("tag") is not None:
        tagged = {b.id for b in models.books_with_tag(query["tag"])}
        books = [b for b in books if b.id in tagged]
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * per_page
    return 200, [book_json(b) for b in books[start:start + per_page]]


def list_authors(body, query):
    return 200, [{"author": name, "books": count} for name, count in models.authors()]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(body.get("title"), body.get("author"),
                               body.get("isbn"), body.get("tags"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def set_reference(body, query):
    body = body or {}
    book_id = body.get("id")
    if book_id is None:
        return 400, {"error": "id is needed"}
    try:
        book = models.set_reference(book_id, body.get("reference", True))
    except ValueError as err:
        message = str(err)
        status = 404 if message == "no such book" else 409
        return status, {"error": message}
    return 200, book_json(book)

def update_book(body, query):
    body = body or {}
    book_id = body.get("id")
    if book_id is None:
        return 400, {"error": "id is needed"}
    changes = {key: body[key] for key in ("title", "author", "tags") if key in body}
    try:
        book = models.change_book(book_id, changes)
    except ValueError as err:
        message = str(err)
        status = 404 if message == "no such book" else 400
        return status, {"error": message}
    return 200, book_json(book)


def remove_book(body, query):
    body = body or {}
    book_id = body.get("id")
    if book_id is None:
        return 400, {"error": "id is needed"}
    try:
        book = models.remove_book(book_id)
    except ValueError as err:
        message = str(err)
        status = 404 if message == "no such book" else 409
        return status, {"error": message}
    return 200, book_json(book)


def list_removed(body, query):
    return 200, [book_json(b) for b in models.REMOVED_BOOKS]


def rate_book(body, query):
    body = body or {}
    try:
        book = models.add_rating(body.get("id"), body.get("stars"))
    except ValueError as err:
        return 404 if str(err) == "no such book" else 400, {"error": str(err)}
    return 200, book_json(book)


def list_top(body, query):
    rated = [b for b in models.BOOKS if models.rating_of(b.id)[0] is not None]
    rated.sort(key=lambda b: (-models.rating_of(b.id)[0], b.id))
    return 200, [book_json(b) for b in rated[:config.TOP_COUNT]]


def list_tags(body, query):
    return 200, [{"tag": tag, "books": count} for tag, count in models.tag_counts()]

def find_by_isbn(body, query):
    book = models.find_isbn(query.get("isbn"))
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def list_members(body, query):
    members = list(models.MEMBERS)
    if query.get("suspended") == "yes":
        members = [m for m in members if models.is_suspended(m.id)]
    return 200, [member_json(m) for m in members]


def create_member(body, query):
    body = body or {}
    try:
        member = models.add_member(body.get("name"), body.get("email"))
    except ValueError as err:
        message = "the email is taken" if str(err) == "that is not an email" else str(err)
        return 400, {"error": message}
    return 201, member_json(member)


def set_member_email(body, query):
    body = body or {}
    try:
        member = models.set_email(body.get("id"), body.get("email"))
    except ValueError as err:
        return (404 if str(err) == "no such member" else 400), {"error": str(err)}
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
    if models.find_member(member_id) is None:
        return 404, {"error": "no such member"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    if models.find_book(book_id).reference:
        return 409, {"error": "the book stays in the library"}
    waiting = models.holds_on(book_id)
    if waiting and waiting[0].member_id != member_id:
        return 409, {"error": "the book is on hold for another member"}
    if models.is_suspended(member_id):
        return 409, {"error": "the member is suspended"}
    if models.count_loans(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    loan = models.lend(book_id, member_id, lent)
    models.remove_hold(book_id, member_id)
    return 201, loan_json(loan)


def list_holds(body, query):
    book_id = to_int(query.get("book_id"))
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    return 200, [hold_json(h) for h in models.holds_on(book_id)]


def create_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    if models.find_member(member_id) is None:
        return 404, {"error": "no such member"}
    loan = models.find_loan(book_id)
    if loan is None and not models.holds_on(book_id):
        return 409, {"error": "the book is available"}
    if loan is not None and loan.member_id == member_id:
        return 409, {"error": "the member has the book"}
    if models.find_hold(book_id, member_id) is not None:
        return 409, {"error": "already on hold"}
    if models.is_suspended(member_id):
        return 409, {"error": "the member is suspended"}
    if models.count_holds(member_id) >= config.MAX_HOLDS:
        return 409, {"error": "the member has too many holds"}
    hold = models.add_hold(book_id, member_id)
    return 201, hold_json(hold)


def cancel_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    if models.find_hold(book_id, member_id) is None:
        return 404, {"error": "no such hold"}
    models.remove_hold(book_id, member_id)
    return 200, {"book_id": book_id, "member_id": member_id}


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


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    returned = None
    if body.get("on") is not None:
        try:
            returned = models.parse_date(body["on"])
        except ValueError as err:
            return 400, {"error": str(err)}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    loan = models.give_back(book_id, returned)
    fine = models.fine_for(loan.due, loan.returned)
    models.add_fine(loan.member_id, fine)
    answer = loan_json(loan)
    answer["fine"] = fine
    waiting = models.holds_on(book_id)
    answer["next_member"] = waiting[0].member_id if waiting else None
    return 200, answer


def list_log(body, query):
    kind = query.get("kind")
    if kind is not None and kind not in models.LOG_KINDS:
        return 400, {"error": "kind must be books, members or loans"}
    return 200, [{"number": e.number, "what": e.what}
                 for e in models.log_entries(kind)]


def clear_log(body, query):
    return 200, {"cleared": models.clear_log()}


def create_renewal(body, query):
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
        on = models.parse_date(query["on"]) if "on" in query else models.today()
    except ValueError as err:
        return 400, {"error": str(err)}
    answer = []
    for loan in models.overdue(on):
        item = loan_json(loan)
        item["days_late"] = (on - loan.due).days
        answer.append(item)
    return 200, answer


def history_json(loan):
    return {
        "book_id": loan.book_id,
        "member_id": loan.member_id,
        "lent": loan.lent.isoformat(),
        "returned": loan.returned.isoformat() if loan.returned else None,
    }


def list_history(body, query):
    history = list(reversed(models.HISTORY))
    if "member_id" in query:
        history = [l for l in history if str(l.member_id) == query["member_id"]]
    if "book_id" in query:
        history = [l for l in history if str(l.book_id) == query["book_id"]]
    return 200, [history_json(l) for l in history[:config.HISTORY_LIMIT]]


def list_stats(body, query):
    counts = {}
    for loan in models.HISTORY:
        counts[loan.book_id] = counts.get(loan.book_id, 0) + 1
    popular = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    popular = [
        {
            "book_id": book_id,
            "title": models.find_book(book_id).title,
            "loans": count,
        }
        for book_id, count in popular[:config.POPULAR_COUNT]
    ]
    return 200, {
        "books": len(models.BOOKS),
        "members": len(models.MEMBERS),
        "loans": len(models.LOANS),
        "returns": sum(loan.returned is not None for loan in models.HISTORY),
        "popular": popular,
    }


def list_fines(body, query):
    return 200, [{"member_id": m.id, "name": m.name, "owes": owes}
                 for m, owes in models.fines()]


def create_payment(body, query):
    body = body or {}
    member_id = body.get("member_id")
    try:
        models.pay(member_id, body.get("amount"))
    except ValueError as err:
        message = str(err)
        status = 404 if message == "no such member" else 400
        return status, {"error": message}
    return 200, member_json(models.find_member(member_id))


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
    ("GET", "/books", list_books),
    ("GET", "/books/top", list_top),
    ("POST", "/books/rate", rate_book),
    ("POST", "/books", create_book),
    ("POST", "/books/reference", set_reference),
    ("POST", "/books/update", update_book),
    ("POST", "/books/remove", remove_book),
    ("GET", "/books/removed", list_removed),
    ("GET", "/authors", list_authors),
    ("GET", "/tags", list_tags),
    ("GET", "/isbn", find_by_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/email", set_member_email),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/loans/renew", create_renewal),
    ("GET", "/loans/overdue", list_overdue),
    ("POST", "/returns", create_return),
    ("GET", "/history", list_history),
    ("GET", "/stats", list_stats),
    ("POST", "/members/suspend", suspend_member),
    ("GET", "/fines", list_fines),
    ("POST", "/payments", create_payment),
    ("GET", "/holds", list_holds),
    ("POST", "/holds", create_hold),
    ("POST", "/holds/cancel", cancel_hold),
]
