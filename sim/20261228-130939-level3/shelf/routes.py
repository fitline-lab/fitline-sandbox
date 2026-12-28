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
    }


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
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * config.PAGE_SIZE
    return 200, [book_json(b) for b in books[start:start + config.PAGE_SIZE]]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(body.get("title"), body.get("author"), body.get("isbn"))
    except ValueError as err:
        return 400, {"error": str(err)}
    models.log("added book %d" % book.id)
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
    models.log("added member %d" % member.id)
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
    if models.find_book(book_id).reference:
        return 409, {"error": "the book stays in the library"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    member = models.find_member(member_id)
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.count_loans(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    loan = models.lend(book_id, member_id)
    models.log("lent book %d to member %d" % (book_id, member_id))
    return 201, loan_json(loan)


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    loan = models.give_back(book_id)
    models.log("book %d came back" % book_id)
    answer = loan_json(loan)
    return 200, answer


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


def log_json(entry):
    return {"number": entry.number, "what": entry.what}


def list_log(body, query):
    kind = query.get("kind")
    if kind is not None and kind not in ("books", "members", "loans"):
        return 400, {"error": "kind must be books, members or loans"}
    entries = list(reversed(models.LOG))
    if kind == "books":
        entries = [entry for entry in entries if entry.what.startswith("added book ")]
    elif kind == "members":
        entries = [entry for entry in entries if entry.what.startswith("added member ")]
    elif kind == "loans":
        entries = [entry for entry in entries
                   if entry.what.startswith("lent book ") or entry.what.startswith("book ")]
    return 200, [log_json(entry) for entry in entries]


def clear_log(body, query):
    count = len(models.LOG)
    models.LOG.clear()
    return 200, {"cleared": count}


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("POST", "/books/reference", set_book_reference),
    ("GET", "/isbn", find_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/suspend", suspend_member),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/returns", create_return),
]
