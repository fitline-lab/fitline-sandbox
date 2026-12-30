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
        "isbn": book.isbn,
        "reference": book.reference,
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


def list_books(body, query):
    books = list(models.BOOKS)
    reference = query.get("reference")
    if reference not in (None, "yes", "no"):
        return 400, {"error": "reference must be yes or no"}
    if reference == "yes":
        books = [book for book in books if book.reference]
    elif reference == "no":
        books = [book for book in books if not book.reference]
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * config.PAGE_SIZE
    return 200, [book_json(b) for b in books[start:start + config.PAGE_SIZE]]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(
            body.get("title"), body.get("author"), body.get("isbn")
        )
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def find_book_by_isbn(body, query):
    isbn = query.get("isbn")
    try:
        isbn = models.normalize_isbn(isbn)
    except ValueError:
        return 404, {"error": "no such book"}
    book = next((b for b in models.BOOKS if b.isbn == isbn), None)
    if book is None:
        return 404, {"error": "no such book"}
    return 200, book_json(book)


def set_book_reference(body, query):
    body = body or {}
    try:
        book = models.set_reference(body.get("id"), body.get("reference", True))
    except ValueError as err:
        message = str(err)
        status = 409 if message in ("the book is out", "too many reference books") else (
            404 if message == "no such book" else 400
        )
        return status, {"error": message}
    return 200, book_json(book)


def list_members(body, query):
    members = list(models.MEMBERS)
    if query.get("suspended") == "yes":
        members = [member for member in members if member.suspended]
    return 200, [member_json(m) for m in members]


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
    member = models.find_member(member_id)
    if member is None:
        return 404, {"error": "no such member"}
    book = models.find_book(book_id)
    if book.reference:
        return 409, {"error": "the book stays in the library"}
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.loan_count(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
    loan = models.lend(book_id, member_id)
    return 201, loan_json(loan)


def suspend_member(body, query):
    body = body or {}
    member_id = body.get("id")
    if member_id is None:
        return 400, {"error": "id is needed"}
    flag = body.get("suspended", True)
    member = models.suspend(member_id, True if flag is None else bool(flag))
    if member is None:
        return 404, {"error": "no such member"}
    return 200, member_json(member)


def create_return(body, query):
    body = body or {}
    book_id = body.get("book_id")
    if book_id is None:
        return 400, {"error": "book_id is needed"}
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    loan = models.give_back(book_id)
    answer = loan_json(loan)
    return 200, answer


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("POST", "/books/reference", set_book_reference),
    ("GET", "/isbn", find_book_by_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/suspend", suspend_member),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/returns", create_return),
]
