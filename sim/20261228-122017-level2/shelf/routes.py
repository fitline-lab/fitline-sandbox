"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models


def book_json(book):
    return {
        "available": not models.is_out(book.id),
        "id": book.id,
        "title": book.title,
        "rating": models.book_rating(book),
        "ratings": models.rating_count(book),
        "author": book.author,
        "isbn": book.isbn,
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
        book = models.add_book(body.get("title"), body.get("author"), body.get("isbn"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def find_isbn(body, query):
    book = models.find_book_by_isbn(query.get("isbn", ""))
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def list_members(body, query):
    members = list(models.MEMBERS)
    if query.get("suspended") == "yes":
        members = [m for m in members if m.suspended]
    return 200, [member_json(m) for m in members]


def create_member(body, query):
    body = body or {}
    try:
        member = models.add_member(body.get("name"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, member_json(member)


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
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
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
    return 201, loan_json(loan)


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    loan = models.give_back(book_id)
    answer = loan_json(loan)
    queue = models.holds_for(book_id)
    answer["next_member"] = queue[0].member_id if queue else None
    return 200, answer


def list_authors(body, query):
    return 200, [{"author": author, "books": count} for author, count in models.authors()]


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("GET", "/isbn", find_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/suspend", suspend_member),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/returns", create_return),
    ("GET", "/books/top", top_books),
    ("POST", "/books/rate", rate_book),
    ("GET", "/authors", list_authors),
    ("GET", "/holds", list_holds),
    ("POST", "/holds", create_hold),
    ("POST", "/holds/cancel", cancel_hold),
]
