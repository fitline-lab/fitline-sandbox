"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models


def book_json(book):
    return {
        "available": not models.is_out(book.id),
        "id": book.id,
        "tags": list(book.tags),
        "title": book.title,
        "rating": models.book_rating(book),
        "ratings": models.rating_count(book),
        "author": book.author,
        "isbn": book.isbn,
        "damage": book.damage,
    }


_book_json_without_reference = book_json


def book_json(book):
    answer = _book_json_without_reference(book)
    answer["reference"] = book.reference
    return answer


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


AVAILABLE = {"yes": True, "no": False}


def list_books(body, query):
    sort = query.get("sort")
    if sort is not None and sort not in ("title", "author"):
        return 400, {"error": "sort must be title or author"}
    available = query.get("available")
    if available is not None and available not in AVAILABLE:
        return 400, {"error": "available must be yes or no"}
    per_page = config.PAGE_SIZE
    if "per_page" in query:
        try:
            per_page = int(query["per_page"])
        except ValueError:
            per_page = 0
        if not 1 <= per_page <= config.MAX_PAGE_SIZE:
            return 400, {"error": "per_page must be a number from %d to %d"
                                  % (1, config.MAX_PAGE_SIZE)}
    books = models.search_books(
        list(models.BOOKS), query.get("q"), sort,
        AVAILABLE[available] if available is not None else None)
    if "tag" in query:
        books = models.books_with_tag(query["tag"], books)
    page = max(int(query.get("page", "1")), 1)
    if "min_rating" in query:
        try:
            least = int(query["min_rating"])
        except ValueError:
            least = None
        if least is None or not 1 <= least <= config.MAX_STARS:
            return 400, {"error": "min_rating must be a number from 1 to %d" % config.MAX_STARS}
        books = [b for b in books if (models.book_rating(b) or 0) >= least]
    start = (page - 1) * per_page
    return 200, [book_json(b) for b in books[start:start + per_page]]


def top_books(body, query):
    return 200, [book_json(b) for b in models.top_books()]


def rate_book(body, query):
    body = body or {}
    try:
        models.rate_book(body.get("id"), body.get("stars"))
    except LookupError as err:
        return 404, {"error": str(err)}
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(models.find_book(body.get("id")))


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(
            body.get("title"), body.get("author"), body.get("isbn"),
            tags=body.get("tags", []))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def update_book(body, query):
    body = body or {}
    changes = {key: body[key] for key in models.BOOK_CHANGES if key in body}
    try:
        book = models.update_book(body.get("id"), changes)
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
    return 200, [book_json(b) for b in models.removed_books()]


def list_tags(body, query):
    return 200, [{"tag": tag, "books": count} for tag, count in sorted(models.tag_counts(), key=lambda x: (-x[1], x[0]))]


def find_isbn(body, query):
    book = models.find_book_by_isbn(query.get("isbn", ""))
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def list_members(body, query):
    members = list(models.MEMBERS)
    if "email" in query:
        try:
            email = models.normalize_email(query["email"])
        except ValueError:
            return 200, []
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
        email = models.check_email(body.get("email"), member)
    except ValueError as err:
        return 400, {"error": str(err)}
    member.email = email
    return 200, member_json(member)

def suspend_member(body, query):
    body = body or {}
    member_id = body.get("id")
    if member_id is None:
        return 400, {"error": "id is needed"}
    member = models.find_member(member_id)
    if member is None:
        return 404, {"error": "no such member"}
    suspended = bool(body.get("suspended", True))
    return 200, member_json(models.set_suspended(member, suspended))


def hold_json(book_id, member_id, position):
    return {
        "book_id": book_id,
        "member_id": member_id,
        "position": position,
    }


def list_holds(body, query):
    try:
        book = models.find_book(int(query.get("book_id", "")))
    except ValueError:
        book = None
    if book is None:
        return 404, {"error": "no such book"}
    queue = models.holds_for(book.id)
    return 200, [hold_json(h.book_id, h.member_id, i) for i, h in enumerate(queue, 1)]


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
    if models.holds_of(member_id) >= config.MAX_HOLDS:
        return 409, {"error": "the member has too many holds"}
    models.add_hold(book_id, member_id)
    position = models.position_of(book_id, member_id)
    return 201, hold_json(book_id, member_id, position)


def cancel_hold(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    if models.find_hold(book_id, member_id) is None:
        return 404, {"error": "no such hold"}
    models.remove_hold(book_id, member_id)
    return 200, {"book_id": book_id, "member_id": member_id}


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
    on = body.get("on")
    try:
        models.parse_date(models.today() if on is None else on)
    except ValueError as err:
        return 400, {"error": str(err)}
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
    models.remove_hold(book_id, member_id)
    loan = models.lend(book_id, member_id)
    if on is not None:
        models.set_lent(loan, on)
    models.write_log("loans", "lent book %d to member %d" % (book_id, member_id))
    return 201, loan_json(loan)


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


def create_renew(body, query):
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
        day = models.parse_date(models.today() if on is None else on)
    except ValueError as err:
        return 400, {"error": str(err)}
    answer = []
    for loan, days in models.overdue(day):
        item = loan_json(loan)
        item["days_late"] = days
        answer.append(item)
    return 200, answer


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    on = body.get("on")
    try:
        day = models.parse_date(models.today() if on is None else on)
    except ValueError as err:
        return 400, {"error": str(err)}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    damage = body.get("damage")
    if damage is not None:
        damage = damage.strip()
        if not damage or len(damage) > config.MAX_DAMAGE_LENGTH:
            return 400, {"error": "damage must be a short text"}
    try:
        loan, fine = models.give_back(book_id, day.isoformat(), damage)
    except LookupError as err:
        return 404, {"error": str(err)}
    except ValueError as err:
        return 400, {"error": str(err)}
    models.write_log("loans", "book %d came back" % book_id)
    answer = loan_json(loan)
    answer["fine"] = fine
    queue = models.holds_for(book_id)
    answer["next_member"] = queue[0].member_id if queue else None
    return 200, answer


def history_json(loan):
    return {
        "book_id": loan.book_id,
        "member_id": loan.member_id,
        "lent": loan.lent,
        "returned": loan.returned,
    }


def list_history(body, query):
    ids = {}
    for name in ("member_id", "book_id"):
        if name in query:
            try:
                ids[name] = int(query[name])
            except ValueError:
                return 400, {"error": "%s must be a number" % name}
    loans = models.history(**ids)
    return 200, [history_json(l) for l in loans]


def stats(body, query):
    popular = [{"book_id": book.id, "title": book.title, "loans": count}
               for book, count in models.popular_books()]
    return 200, {
        "books": len(models.BOOKS),
        "members": len(models.MEMBERS),
        "loans": len(models.LOANS),
        "returns": models.returns_count(),
        "popular": popular,
    }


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
                 for m in models.debtors()]


def list_damaged(body, query):
    return 200, [book_json(b) for b in models.BOOKS if b.damage is not None]


def repair_book(body, query):
    book_id = (body or {}).get("id")
    book = models.find_book(book_id)
    if book is None:
        return 404, {"error": "no such book"}
    if book.damage is None:
        return 409, {"error": "the book is not damaged"}
    book.damage = None
    return 200, book_json(book)


_create_loan_without_reference = create_loan


def create_loan(body, query):
    body = body or {}
    book = models.find_book(body.get("book_id"))
    if book is not None and book.reference:
        return 409, {"error": "the book stays in the library"}
    return _create_loan_without_reference(body, query)


_list_books_without_reference = list_books


def list_books(body, query):
    reference = query.get("reference")
    if reference is None:
        return _list_books_without_reference(body, query)
    if reference not in ("yes", "no"):
        return 400, {"error": "reference must be yes or no"}
    wanted = reference == "yes"
    original_books = models.BOOKS
    models.BOOKS = [book for book in original_books if book.reference == wanted]
    try:
        filtered_query = dict(query)
        filtered_query.pop("reference", None)
        return _list_books_without_reference(body, filtered_query)
    finally:
        models.BOOKS = original_books


def list_authors(body, query):
    return 200, [{"author": author, "books": count} for author, count in models.authors()]


def list_log(body, query):
    kind = query.get("kind")
    if kind is not None and kind not in models.LOG_KINDS:
        return 400, {"error": "kind must be books, members or loans"}
    return 200, [{"number": e.number, "what": e.what} for e in models.log_entries(kind)]


def clear_log(body, query):
    return 200, {"cleared": models.clear_log()}


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("GET", "/books/damaged", list_damaged),
    ("POST", "/books/repair", repair_book),
    ("POST", "/books", create_book),
    ("GET", "/tags", list_tags),
    ("GET", "/isbn", find_isbn),
    ("POST", "/books/reference", set_book_reference),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/email", set_member_email),
    ("POST", "/members/suspend", suspend_member),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/loans/renew", create_renew),
    ("GET", "/loans/overdue", list_overdue),
    ("POST", "/returns", create_return),
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
    ("GET", "/books/top", top_books),
    ("POST", "/books/rate", rate_book),
    ("POST", "/books/update", update_book),
    ("POST", "/books/remove", remove_book),
    ("GET", "/books/removed", list_removed),
    ("GET", "/authors", list_authors),
    ("GET", "/history", list_history),
    ("GET", "/stats", stats),
    ("POST", "/payments", create_payment),
    ("GET", "/fines", list_fines),
    ("GET", "/holds", list_holds),
    ("POST", "/holds", create_hold),
    ("POST", "/holds/cancel", cancel_hold),
]
