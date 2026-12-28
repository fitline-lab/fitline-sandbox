"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models


def book_json(book):
    return {
        "id": book.id,
        "available": not models.is_out(book.id),
        "title": book.title,
        "author": book.author,
        "reference": book.reference,
        "isbn": book.isbn,
        "damage": book.damage,
        "reference": book.reference,
    }


def page_size(query):
    """The per_page value, or config.PAGE_SIZE. Raise ValueError when it is out of range."""
    raw = query.get("per_page")
    if raw is None:
        return config.PAGE_SIZE
    try:
        size = int(raw)
    except ValueError:
        size = 0
    if not 1 <= size <= config.MAX_PAGE_SIZE:
        raise ValueError("per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE)
    return size


def member_json(member):
    return {
        "id": member.id,
        "name": member.name,
        "suspended": member.suspended,
        "loans": models.count_loans(member.id),
    }


def loan_json(loan):
    return {
        "book_id": loan.book_id,
        "member_id": loan.member_id,
    }


def list_books(body, query):
    books = list(models.BOOKS)
    if "reference" in query:
        if query["reference"] not in ("yes", "no"):
            return 400, {"error": "reference must be yes or no"}
        want_reference = query["reference"] == "yes"
        books = [book for book in books if book.reference == want_reference]
    try:
        books = models.select_books(
            books,
            q=query.get("q"),
            sort=query.get("sort"),
            available=query.get("available"),
        )
        size = page_size(query)
    except ValueError as err:
        return 400, {"error": str(err)}
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * size
    return 200, [book_json(b) for b in books[start:start + size]]


def list_authors(body, query):
    return 200, [{"author": name, "books": n} for name, n in models.authors()]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(body.get("title"), body.get("author"), body.get("isbn"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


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
    member = models.find_member(member_id)
    if member is None:
        return 404, {"error": "no such member"}
    suspended = bool(body.get("suspended", True))
    models.set_suspended(member, suspended)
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


def _book_is_damaged(book_id):
    return models.find_book(book_id).damage is not None


def create_loan(body, query):
    body = body or {}
    book_id, member_id = body.get("book_id"), body.get("member_id")
    if book_id is None or member_id is None:
        return 400, {"error": "book_id and member_id are needed"}
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    if models.find_member(member_id) is None:
        return 404, {"error": "no such member"}
    if models.find_book(book_id).reference:
        return 409, {"error": "the book stays in the library"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    if _book_is_damaged(book_id):
        return 409, {"error": "the book is damaged"}
    queue = models.holds_for(book_id)
    if queue and queue[0].member_id != member_id:
        return 409, {"error": "the book is on hold for another member"}
    member = models.find_member(member_id)
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.count_loans(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    loan = models.lend(book_id, member_id)
    hold = models.find_hold(book_id, member_id)
    if hold is not None:
        models.remove_hold(hold)
    return 201, loan_json(loan)


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    damage = body.get("damage")
    if damage is not None:
        damage = damage.strip()
        if not 1 <= len(damage) <= config.MAX_DAMAGE_LENGTH:
            return 400, {"error": "damage must be a short text"}
    loan = models.give_back(book_id)
    models.find_book(book_id).damage = damage
    answer = loan_json(loan)
    queue = models.holds_for(book_id)
    answer["next_member"] = queue[0].member_id if queue else None
    return 200, answer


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
def hold_json(hold, position):
    return {
        "book_id": hold.book_id,
        "member_id": hold.member_id,
        "position": position,
    }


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
    return 201, hold_json(models.find_hold(book_id, member_id), position)


def list_holds(body, query):
    try:
        book_id = int(query.get("book_id"))
    except (TypeError, ValueError):
        book_id = None
    if models.find_book(book_id) is None:
        return 404, {"error": "no such book"}
    queue = models.holds_for(book_id)
    return 200, [hold_json(h, i) for i, h in enumerate(queue, 1)]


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
    if body.get("id") is None:
        return 400, {"error": "id is needed"}
    reference = body.get("reference", True)
    try:
        book = models.set_reference(body["id"], reference)
    except ValueError as err:
        message = str(err)
        status = 409 if message in ("the book is out", "too many reference books") else 404
        return status, {"error": message}
    return 200, book_json(book)


# Renewal and overdue handlers intentionally precede the route table so the
# routes can be registered without modifying the reference-book section.
# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("GET", "/books/damaged", list_damaged),
    ("POST", "/books/repair", repair_book),
    ("POST", "/books", create_book),
    ("POST", "/books/reference", set_book_reference),
    ("GET", "/isbn", find_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/suspend", suspend_member),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/returns", create_return),
    ("GET", "/authors", list_authors),
    ("POST", "/holds", create_hold),
    ("GET", "/holds", list_holds),
    ("POST", "/holds/cancel", cancel_hold),
]
