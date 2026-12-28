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
        "damage": book.damage,
        "rating": models.rating_of(book),
        "ratings": models.ratings_count(book),
        "tags": list(book.tags),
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
    }


def list_books(body, query):
    available = query.get("available")
    if available is not None:
        if available not in ("yes", "no"):
            return 400, {"error": "available must be yes or no"}
        available = available == "yes"
    try:
        books = models.select_books(query.get("q", ""), query.get("sort"), available)
        if query.get("tag") is not None:
            tag = query["tag"].strip().lower()
            books = [book for book in books if tag in book.tags]
    except ValueError as err:
        return 400, {"error": str(err)}
    if "reference" in query:
        value = query["reference"]
        if value not in ("yes", "no"):
            return 400, {"error": "reference must be yes or no"}
        is_reference = value == "yes"
        books = [book for book in books if book.reference == is_reference]
    if "min_rating" in query:
        try:
            minimum = int(query["min_rating"])
        except ValueError:
            minimum = None
        if minimum is None or not 1 <= minimum <= config.MAX_STARS:
            message = "min_rating must be a number from 1 to %d" % config.MAX_STARS
            return 400, {"error": message}
        books = [b for b in books
                 if models.rating_of(b) is not None and models.rating_of(b) >= minimum]
    if "tag" in query:
        tag = query["tag"].strip().lower()
        books = [b for b in books if tag in b.tags]
    size = config.PAGE_SIZE
    if "per_page" in query:
        try:
            size = int(query["per_page"])
        except ValueError:
            size = 0
        if not 1 <= size <= config.MAX_PAGE_SIZE:
            message = "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE
            return 400, {"error": message}
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * size
    return 200, [book_json(b) for b in books[start:start + size]]


def list_authors(body, query):
    return 200, [{"author": name, "books": count} for name, count in models.author_counts()]


def rate_book(body, query):
    body = body or {}
    try:
        book = models.rate(body.get("id"), body.get("stars"))
    except models.NoSuchBook as err:
        return 404, {"error": str(err)}
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(book)


def top_books(body, query):
    return 200, [book_json(b) for b in models.top_books()]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(body.get("title"), body.get("author"), body.get("isbn"), body.get("tags"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def update_book(body, query):
    body = body or {}
    book = models.find_book(body.get("id"))
    if book is None:
        return 404, {"error": "no such book"}
    changes = {key: body[key] for key in ("title", "author", "tags") if key in body}
    try:
        book = models.update_book(book.id, changes)
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(book)


def remove_book(body, query):
    body = body or {}
    book_id = body.get("id")
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    try:
        book = models.remove_book(book_id)
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, book_json(book)


def list_removed_books(body, query):
    return 200, [book_json(b) for b in models.REMOVED]


def list_tags(body, query):
    counts = {}
    for book in models.BOOKS:
        for tag in book.tags:
            counts[tag] = counts.get(tag, 0) + 1
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return 200, [{"tag": tag, "books": n} for tag, n in ordered]


def find_book_by_isbn(body, query):
    book = models.find_isbn(query.get("isbn"))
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


def create_member(body, query):
    body = body or {}
    try:
        email = body["email"] if "email" in body else None
        member = models.add_member(body.get("name"), email)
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
    book = models.find_book(book_id)
    on = body.get("on")
    if on is not None:
        try:
            models.parse_date(on)
        except ValueError as err:
            return 400, {"error": str(err)}
    if book is None:
        return 404, {"error": "no such book"}
    member = models.find_member(member_id)
    if member is None:
        return 404, {"error": "no such member"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    if book.reference:
        return 409, {"error": "the book stays in the library"}
    queue = models.holds_for(book_id)
    if queue and queue[0].member_id != member_id:
        return 409, {"error": "the book is on hold for another member"}
    if models.find_book(book_id).damage is not None:
        return 409, {"error": "the book is damaged"}
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.count_loans(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    loan = models.lend(book_id, member_id, on)
    return 201, loan_json(loan)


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
    if reference and not book.reference and len(models.reference_books()) >= config.MAX_REFERENCE_BOOKS:
        return 409, {"error": "too many reference books"}
    models.set_reference(book, reference)
    return 200, book_json(book)


def suspend_member(body, query):
    body = body or {}
    member_id = body.get("id")
    if member_id is None:
        return 400, {"error": "id is needed"}
    member = models.find_member(member_id)
    if member is None:
        return 404, {"error": "no such member"}
    flag = body.get("suspended")
    suspended = True if flag is None else bool(flag)
    models.set_suspended(member, suspended)
    return 200, member_json(member)


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    return_on = body.get("on")
    on = return_on
    try:
        on = models.parse_date(on) if on is not None else models.today()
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
    loan = models.give_back(book_id, return_on, damage)
    fine = models.fine_for(loan, on)
    member = models.find_member(loan.member_id)
    if member is not None:
        member.owes += fine
    answer = loan_json(loan)
    answer["fine"] = fine
    queue = models.holds_for(book_id)
    answer["next_member"] = queue[0].member_id if queue else None
    return 200, answer

def list_history(body, query):
    history = list(reversed(models.HISTORY))
    for key in ("member_id", "book_id"):
        if key in query:
            try:
                value = int(query[key])
            except ValueError:
                value = None
            history = [item for item in history if getattr(item, key) == value]
    return 200, [{"book_id": item.book_id, "member_id": item.member_id,
                  "lent": item.lent, "returned": item.returned}
                 for item in history[:config.HISTORY_LIMIT]]

def list_stats(body, query):
    counts = {}
    for item in models.HISTORY:
        counts[item.book_id] = counts.get(item.book_id, 0) + 1
    popular = sorted(counts, key=lambda book_id: (-counts[book_id], book_id))
    return 200, {"books": len(models.BOOKS), "members": len(models.MEMBERS),
                 "loans": len(models.LOANS),
                 "returns": sum(item.returned is not None for item in models.HISTORY),
                 "popular": [{"book_id": book_id,
                              "title": models.find_book(book_id).title,
                              "loans": counts[book_id]}
                             for book_id in popular[:config.POPULAR_COUNT]]}


def create_payment(body, query):
    body = body or {}
    member = models.find_member(body.get("member_id"))
    if member is None:
        return 404, {"error": "no such member"}
    try:
        models.pay(member, body.get("amount"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, member_json(member)


def list_fines(body, query):
    return 200, [
        {"member_id": m.id, "name": m.name, "owes": m.owes}
        for m in models.debtors()
    ]


def queue_json(book_id):
    return [
        {"book_id": h.book_id, "member_id": h.member_id, "position": position}
        for position, h in enumerate(models.holds_for(book_id), 1)
    ]


def list_holds(body, query):
    try:
        book = models.find_book(int(query.get("book_id")))
    except (TypeError, ValueError):
        book = None
    if book is None:
        return 404, {"error": "no such book"}
    return 200, queue_json(book.id)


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
    return 201, {"book_id": book_id, "member_id": member_id, "position": position}


def cancel_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    hold = models.find_hold(book_id, member_id)
    if hold is None:
        return 404, {"error": "no such hold"}
    models.remove_hold(hold)
    return 200, {"book_id": hold.book_id, "member_id": hold.member_id}


def list_log(body, query):
    kind = query.get("kind")
    if kind is not None and kind not in models.LOG_KINDS:
        return 400, {"error": "kind must be books, members or loans"}
    return 200, [{"number": e.number, "what": e.what} for e in models.log_entries(kind)]


def clear_log(body, query):
    return 200, {"cleared": models.clear_log()}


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
    text = query.get("on")
    try:
        on = models.parse_date(text) if text is not None else models.today()
    except ValueError as err:
        return 400, {"error": str(err)}
    answer = []
    for loan, days_late in models.overdue(on):
        row = loan_json(loan)
        row["days_late"] = days_late
        answer.append(row)
    return 200, answer


def repair_book(body, query):
    book_id = (body or {}).get("id")
    book = models.find_book(book_id)
    if book is None:
        return 404, {"error": "no such book"}
    if book.damage is None:
        return 409, {"error": "the book is not damaged"}
    book.damage = None
    return 200, book_json(book)


def list_damaged(body, query):
    return 200, [book_json(b) for b in models.BOOKS if b.damage is not None]


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("POST", "/books/update", update_book),
    ("POST", "/books/remove", remove_book),
    ("GET", "/books/removed", list_removed_books),
    ("POST", "/books/rate", rate_book),
    ("GET", "/books/top", top_books),
    ("GET", "/tags", list_tags),
    ("GET", "/authors", list_authors),
    ("GET", "/isbn", find_book_by_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/email", update_member_email),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/loans/renew", renew_loan),
    ("GET", "/loans/overdue", list_overdue),
    ("POST", "/returns", create_return),
    ("GET", "/history", list_history),
    ("GET", "/stats", list_stats),
    ("POST", "/books/reference", set_book_reference),
    ("POST", "/books/repair", repair_book),
    ("GET", "/books/damaged", list_damaged),
    ("POST", "/members/suspend", suspend_member),
    ("POST", "/payments", create_payment),
    ("GET", "/fines", list_fines),
    ("GET", "/holds", list_holds),
    ("POST", "/holds", create_hold),
    ("POST", "/holds/cancel", cancel_hold),
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
]
