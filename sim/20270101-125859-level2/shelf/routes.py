"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from datetime import date

from shelf import config, models


def book_json(book):
    answer = {
        "available": not models.is_out(book.id),
        "id": book.id,
        "title": book.title,
        "author": book.author,
        "reference": book.reference,
        "isbn": book.isbn,
        "tags": list(book.tags),
    }
    answer.update(rating_json(book))
    return answer


def rating_json(book):
    rating, ratings = models.book_rating(book.id)
    return {"rating": rating, "ratings": ratings}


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


def day_or_today(text):
    """The date that text names, or today when text is None. Raise ValueError if it names no date."""
    if text is None:
        return date.today()
    return models.parse_date(text)


def parse_yes_no(value):
    """None stays None; yes is True, no is False; anything else is an error."""
    if value is None:
        return None
    if value == "yes":
        return True
    if value == "no":
        return False
    raise ValueError("available must be yes or no")


def parse_per_page(value):
    """None stays None; otherwise a number from 1 to config.MAX_PAGE_SIZE."""
    if value is None:
        return None
    try:
        number = int(value)
    except ValueError:
        number = 0
    if not 1 <= number <= config.MAX_PAGE_SIZE:
        raise ValueError("per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE)
    return number


def list_books(body, query):
    try:
        sort = models.check_sort(query.get("sort"))
        available = parse_yes_no(query.get("available"))
        per_page = parse_per_page(query.get("per_page"))
    except ValueError as err:
        return 400, {"error": str(err)}
    books = models.select_books(query.get("q", ""), sort, available)
    if "tag" in query:
        tagged = {b.id for b in models.books_with_tag(query["tag"])}
        books = [b for b in books if b.id in tagged]
    if "min_rating" in query:
        try:
            low = int(query["min_rating"])
        except ValueError:
            low = None
        if low is None or not 1 <= low <= config.MAX_STARS:
            error = "min_rating must be a number from 1 to %d" % config.MAX_STARS
            return 400, {"error": error}
        books = [b for b in books if _rated_at_least(b, low)]
    if "reference" in query:
        if query["reference"] not in ("yes", "no"):
            return 400, {"error": "reference must be yes or no"}
        wanted = query["reference"] == "yes"
        books = [book for book in books if book.reference == wanted]
    page = max(int(query.get("page", "1")), 1)
    size = per_page or config.PAGE_SIZE
    start = (page - 1) * size
    return 200, [book_json(b) for b in books[start:start + size]]


def list_authors(body, query):
    return 200, [{"author": a, "books": n} for a, n in models.authors()]


def _rated_at_least(book, low):
    rating, _ = models.book_rating(book.id)
    return rating is not None and rating >= low


def rate_book(body, query):
    body = body or {}
    book_id, stars = body.get("id"), body.get("stars")
    book = models.find_book(book_id)
    if book is None:
        return 404, {"error": "no such book"}
    try:
        models.add_rating(book_id, stars)
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(book)


def best_rated_books():
    """The books with a rating, the highest rating first, equal ones by id,
    at most TOP_COUNT of them."""
    rated = []
    for book in models.BOOKS:
        rating, _ = models.book_rating(book.id)
        if rating is not None:
            rated.append((rating, book))
    rated.sort(key=lambda pair: (-pair[0], pair[1].id))
    return [book for _, book in rated[:config.TOP_COUNT]]


def top_books(body, query):
    return 200, [book_json(b) for b in best_rated_books()]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(
            body.get("title"),
            body.get("author"),
            isbn=body.get("isbn"),
            tags=body.get("tags", []),
        )
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def update_book(body, query):
    body = body or {}
    book = models.find_book(body.get("id"))
    if book is None:
        return 404, {"error": "no such book"}
    changes = {k: body.get(k) for k in ("title", "author", "tags")}
    if all(v is None for v in changes.values()):
        return 400, {"error": "nothing to change"}
    try:
        models.change_book(book, **changes)
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, book_json(book)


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


def find_book_by_isbn(body, query):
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
    member = models.find_member(member_id)
    if member is None:
        return 404, {"error": "no such member"}
    suspended = body.get("suspended")
    if suspended is None:
        suspended = True
    models.set_suspended(member, suspended)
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
        member = models.set_member_email(member, body.get("email"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, member_json(member)


def list_loans(body, query):
    return 200, [loan_json(l) for l in models.LOANS]


def hold_json(hold):
    return {
        "book_id": hold.book_id,
        "member_id": hold.member_id,
        "position": models.position(hold),
    }


def create_loan(body, query):
    body = body or {}
    try:
        lent = day_or_today(body.get("on"))
    except ValueError as err:
        return 400, {"error": str(err)}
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
    if models.count_loans(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    queue = models.holds_on(book_id)
    if queue and queue[0].member_id != member_id:
        return 409, {"error": "the book is on hold for another member"}
    if queue:
        models.remove_hold(queue[0])
    loan = models.lend(book_id, member_id, lent)
    return 201, loan_json(loan)


def list_overdue(body, query):
    try:
        on = day_or_today(query.get("on"))
    except ValueError as err:
        return 400, {"error": str(err)}
    answer = []
    for loan in models.overdue(on):
        item = loan_json(loan)
        item["days_late"] = models.days_late(loan, on)
        answer.append(item)
    return 200, answer


def create_renew(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    try:
        loan = models.renew(book_id)
    except models.NotOut as err:
        return 404, {"error": str(err)}
    except models.NoRenewals as err:
        return 409, {"error": str(err)}
    return 200, loan_json(loan)


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    try:
        on = day_or_today(body.get("on"))
    except ValueError as err:
        return 400, {"error": str(err)}
    loan = models.find_loan(book_id)
    if loan is None:
        return 404, {"error": "the book is not out"}
    fine = models.fine_for(loan, on)
    models.give_back(book_id, on)
    member = models.find_member(loan.member_id)
    if member is not None and fine:
        models.add_fine(member, fine)
    answer = loan_json(loan)
    queue = models.holds_on(book_id)
    answer["next_member"] = queue[0].member_id if queue else None
    answer["fine"] = fine
    return 200, answer


def history_json(entry):
    return {
        "book_id": entry.book_id,
        "member_id": entry.member_id,
        "lent": entry.lent,
        "returned": entry.returned,
    }


def list_history(body, query):
    try:
        member_id = _number_in(query, "member_id")
        book_id = _number_in(query, "book_id")
    except ValueError:
        return 200, []  # no loan has an id that is not a number
    return 200, [history_json(e) for e in models.history(member_id, book_id)]


def _number_in(query, name):
    """The number under name in the query, or None when it is not given."""
    if name not in query:
        return None
    return int(query[name])


def show_stats(body, query):
    popular = []
    for book_id, loans in models.popular_books():
        book = models.find_any_book(book_id)
        popular.append({
            "book_id": book_id,
            "title": book.title if book else None,
            "loans": loans,
        })
    return 200, {
        "books": len(models.BOOKS),
        "members": len(models.MEMBERS),
        "loans": len(models.LOANS),
        "returns": models.returns_count(),
        "popular": popular,
    }


def create_payment(body, query):
    body = body or {}
    member = models.find_member(body.get("member_id"))
    if member is None:
        return 404, {"error": "no such member"}
    try:
        models.pay_fine(member, body.get("amount"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, member_json(member)


def list_fines(body, query):
    return 200, [
        {"member_id": m.id, "name": m.name, "owes": m.owes}
        for m in models.fines_owed()
    ]


def list_holds(body, query):
    try:
        book_id = int(query.get("book_id", ""))
    except ValueError:
        return 404, {"error": "no such book"}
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
    member = models.find_member(member_id)
    if member is None:
        return 404, {"error": "no such member"}
    if models.find_loan(book_id) is None and not models.holds_on(book_id):
        return 409, {"error": "the book is available"}
    loan = models.find_loan(book_id)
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
    hold = models.find_hold(book_id, member_id)
    if hold is None:
        return 404, {"error": "no such hold"}
    models.remove_hold(hold)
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
    if reference and not book.reference and len(models.REFERENCE_BOOKS) >= config.MAX_REFERENCE_BOOKS:
        return 409, {"error": "too many reference books"}
    return 200, book_json(models.set_reference(book, reference))


def list_log(body, query):
    if "kind" in query and query["kind"] not in models.LOG_KINDS:
        return 400, {"error": "kind must be books, members or loans"}
    entries = models.log_entries(query.get("kind"))
    return 200, [{"number": e.number, "what": e.what} for e in entries]


def clear_log(body, query):
    return 200, {"cleared": models.clear_log()}


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("GET", "/tags", list_tags),
    ("GET", "/isbn", find_book_by_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/email", update_member_email),
    ("POST", "/members/suspend", suspend_member),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("GET", "/loans/overdue", list_overdue),
    ("POST", "/loans/renew", create_renew),
    ("POST", "/returns", create_return),
    ("GET", "/history", list_history),
    ("GET", "/stats", show_stats),
    ("GET", "/holds", list_holds),
    ("POST", "/holds", create_hold),
    ("POST", "/holds/cancel", cancel_hold),
    ("POST", "/books/reference", set_book_reference),
    ("GET", "/authors", list_authors),
    ("POST", "/books/rate", rate_book),
    ("GET", "/books/top", top_books),
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
    ("POST", "/books/update", update_book),
    ("POST", "/books/remove", remove_book),
    ("GET", "/books/removed", list_removed),
    ("POST", "/payments", create_payment),
    ("GET", "/fines", list_fines),
]
