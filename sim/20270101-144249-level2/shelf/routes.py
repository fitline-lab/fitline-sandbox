"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

import re

from shelf import config, models


def book_json(book):
    return {
        "rating": models.rating_of(book.id),
        "ratings": models.rating_count(book.id),
        "id": book.id,
        "tags": list(book.tags),
        "available": not models.is_out(book),
        "title": book.title,
        "author": book.author,
        "isbn": book.isbn,
        "reference": book.reference,
    }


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
        "lent": loan.lent,
        "due": loan.due,
        "renewals": loan.renewals,
        "returned": loan.returned,
    }


# The values of the available query: yes is True (not lent), no is False (lent).
AVAILABLE = {"yes": True, "no": False}


def whole_stars(text):
    """The number in a query value, or None when it is not a whole number from 1 to MAX_STARS."""
    if not re.fullmatch(r"[0-9]+", text):
        return None
    number = int(text)
    if 1 <= number <= config.MAX_STARS:
        return number
    return None


def read_per_page(query):
    """per_page from the query, or config.PAGE_SIZE. Raise ValueError when it is out of range."""
    if "per_page" not in query:
        return config.PAGE_SIZE
    try:
        per_page = int(query["per_page"])
    except ValueError:
        per_page = 0
    if not 1 <= per_page <= config.MAX_PAGE_SIZE:
        raise ValueError("per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE)
    return per_page


def list_books(body, query):
    sort = query.get("sort")
    if sort is not None and sort not in models.SORTS:
        return 400, {"error": "sort must be title or author"}
    available = query.get("available")
    if available is not None and available not in AVAILABLE:
        return 400, {"error": "available must be yes or no"}
    try:
        per_page = read_per_page(query)
    except ValueError as err:
        return 400, {"error": str(err)}
    books = models.find_books(query.get("q"), sort, AVAILABLE.get(available))
    if query.get("reference") == "yes":
        books = [book for book in books if book.reference]
    if "min_rating" in query:
        minimum = whole_stars(query["min_rating"])
        if minimum is None:
            message = "min_rating must be a number from 1 to %d" % config.MAX_STARS
            return 400, {"error": message}
        books = [b for b in books
                 if models.rating_of(b.id) is not None and models.rating_of(b.id) >= minimum]
    if "tag" in query:
        tag = query["tag"].strip().lower()
        books = [b for b in books if tag in b.tags]
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * per_page
    return 200, [book_json(b) for b in books[start:start + per_page]]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(body.get("title"), body.get("author"),
                               body.get("isbn"), body.get("tags"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def update_book(body, query):
    body = body or {}
    try:
        book = models.update_book(body.get("id"), body)
    except LookupError as err:
        return 404, {"error": str(err)}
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


def list_removed(body, query):
    return 200, [book_json(b) for b in models.REMOVED_BOOKS]


def set_book_reference(body, query):
    body = body or {}
    book_id = body.get("id")
    if book_id is None:
        return 400, {"error": "id is needed"}
    book = models.find_book(book_id)
    if book is None:
        return 404, {"error": "no such book"}
    if body.get("reference", True) and models.is_out(book):
        return 409, {"error": "the book is out"}
    try:
        models.set_reference(book, body.get("reference", True))
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, book_json(book)


def find_isbn(body, query):
    book = models.find_book_by_isbn(query.get("isbn"))
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def list_members(body, query):
    members = list(models.MEMBERS)
    if "email" in query:
        member = models.find_member_by_email(query["email"])
        members = [member] if member is not None else []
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
    if models.find_member(member_id) is None:
        return 404, {"error": "no such member"}
    if models.find_book(book_id).reference:
        return 409, {"error": "the book stays in the library"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    member = models.find_member(member_id)
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.count_loans(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    if getattr(models.find_book(book_id), "damage", None) is not None:
        return 409, {"error": "the book is damaged"}
    queue = models.holds_of(book_id)
    if queue and queue[0].member_id != member_id:
        return 409, {"error": "the book is on hold for another member"}
    loan = models.lend(book_id, member_id, on)
    return 201, loan_json(loan)


def create_renewal(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    try:
        loan = models.renew(book_id)
    except models.NotOut:
        return 404, {"error": "the book is not out"}
    except models.NoRenewalsLeft:
        return 409, {"error": "no renewals left"}
    return 200, loan_json(loan)


def list_overdue(body, query):
    try:
        on = models.parse_day(query.get("on", models.today_text()))
    except ValueError as err:
        return 400, {"error": str(err)}
    answer = []
    for loan in models.overdue(on):
        item = loan_json(loan)
        item["days_late"] = (on - models.parse_day(loan.due)).days
        answer.append(item)
    return 200, answer


def create_suspend(body, query):
    body = body or {}
    member_id = body.get("id")
    if member_id is None:
        return 400, {"error": "id is needed"}
    suspended = body.get("suspended", True)
    member = models.set_suspended(member_id, suspended)
    if member is None:
        return 404, {"error": "no such member"}
    return 200, member_json(member)


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    on = body.get("on")
    if on is None:
        on = models.today_text()
    try:
        day = models.parse_day(on)
    except ValueError as err:
        return 400, {"error": str(err)}
    loan = models.find_loan(book_id)
    if loan is None:
        return 404, {"error": "the book is not out"}
    damage = body.get("damage")
    if damage is not None:
        if not isinstance(damage, str) or not 1 <= len(damage.strip()) <= config.MAX_DAMAGE_LENGTH:
            return 400, {"error": "damage must be a short text"}
    fine = models.fine_for(loan.due, day)
    loan = models.give_back(book_id)
    loan.returned = day.isoformat()
    if damage is not None:
        models.find_book(book_id).damage = damage.strip()
    member = models.find_member(loan.member_id)
    if member is not None:
        member.owes += fine
    answer = loan_json(loan)
    queue = models.holds_of(book_id)
    answer["next_member"] = queue[0].member_id if queue else None
    answer["fine"] = fine
    return 200, answer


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


def hold_json(hold):
    return {
        "book_id": hold.book_id,
        "member_id": hold.member_id,
        "position": models.queue_position(hold.book_id, hold.member_id),
    }


def list_holds(body, query):
    try:
        book_id = int(query.get("book_id", ""))
    except ValueError:
        book_id = None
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
    if models.count_holds(member_id) >= config.MAX_HOLDS:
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


def list_tags(body, query):
    return 200, [{"tag": t, "books": n} for t, n in models.tag_counts()]


def list_history(body, query):
    def number(name):
        return int(query[name]) if name in query else None
    return 200, [loan_json(l) for l in models.history(number("member_id"), number("book_id"))]


def list_stats(body, query):
    popular = []
    books = sorted(((models.loan_count(book.id), book) for book in models.BOOKS),
                   key=lambda pair: (-pair[0], pair[1].id))
    for count, book in books[:config.POPULAR_COUNT]:
        if count:
            popular.append({"book_id": book.id, "title": book.title, "loans": count})
    return 200, {"books": len(models.BOOKS), "members": len(models.MEMBERS),
                 "loans": len([l for l in models.LOANS if l.returned is None]),
                 "returns": len([l for l in models.LOANS if l.returned is not None]),
                 "popular": popular}


def list_authors(body, query):
    return 200, [{"author": a, "books": n} for a, n in models.authors()]


def rate_book(body, query):
    body = body or {}
    try:
        book = models.rate_book(body.get("id"), body.get("stars"))
    except LookupError as err:
        return 404, {"error": str(err)}
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(book)


def list_top_books(body, query):
    return 200, [book_json(b) for b in models.top_books(config.TOP_COUNT)]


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


def list_damaged(body, query):
    return 200, [book_json(book) for book in models.BOOKS if getattr(book, "damage", None) is not None]


def repair_book(body, query):
    body = body or {}
    book = models.find_book(body.get("id"))
    if book is None:
        return 404, {"error": "no such book"}
    if getattr(book, "damage", None) is None:
        return 409, {"error": "the book is not damaged"}
    return 200, book_json(models.repair(book))


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("POST", "/books/update", update_book),
    ("POST", "/books/remove", remove_book),
    ("GET", "/books/removed", list_removed),
    ("POST", "/books/reference", set_book_reference),
    ("GET", "/isbn", find_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/email", update_member_email),
    ("POST", "/members/suspend", create_suspend),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("GET", "/holds", list_holds),
    ("POST", "/holds", create_hold),
    ("POST", "/holds/cancel", cancel_hold),
    ("POST", "/loans/renew", create_renewal),
    ("GET", "/loans/overdue", list_overdue),
    ("POST", "/returns", create_return),
    ("POST", "/payments", create_payment),
    ("GET", "/fines", list_fines),
    ("GET", "/tags", list_tags),
    ("GET", "/history", list_history),
    ("GET", "/stats", list_stats),
    ("POST", "/books/rate", rate_book),
    ("GET", "/books/top", list_top_books),
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
    ("GET", "/authors", list_authors),
    ("GET", "/books/damaged", list_damaged),
    ("POST", "/books/repair", repair_book),
]
