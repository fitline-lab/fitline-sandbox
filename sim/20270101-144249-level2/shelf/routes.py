"""HTTP handlers and the route table.

A handler takes the request body (a dict, or None) and the query (a dict),
and returns (status, data).
"""

from shelf import config, models


def book_json(book):
    return {
        "id": book.id,
        "available": not models.is_out(book),
        "title": book.title,
        "author": book.author,
    }


def member_json(member):
    return {
        "id": member.id,
        "name": member.name,
    }


def loan_json(loan):
    return {
        "book_id": loan.book_id,
        "member_id": loan.member_id,
    }


# The values of the available query: yes is True (not lent), no is False (lent).
AVAILABLE = {"yes": True, "no": False}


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
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * per_page
    return 200, [book_json(b) for b in books[start:start + per_page]]


def create_book(body, query):
    body = body or {}
    try:
        book = models.add_book(body.get("title"), body.get("author"))
    except ValueError as err:
        return 400, {"error": str(err)}
    return 201, book_json(book)


def list_authors(body, query):
    return 200, [{"author": a, "books": n} for a, n in models.authors()]


def list_members(body, query):
    members = list(models.MEMBERS)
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
    if models.find_member(member_id) is None:
        return 404, {"error": "no such member"}
    if models.find_loan(book_id) is not None:
        return 409, {"error": "the book is out"}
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
    return 200, answer


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/returns", create_return),
    ("GET", "/authors", list_authors),
]
