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
        "title": book.title,
        "author": book.author,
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


def whole_stars(text):
    """The number in a query value, or None when it is not a whole number from 1 to MAX_STARS."""
    if not re.fullmatch(r"[0-9]+", text):
        return None
    number = int(text)
    if 1 <= number <= config.MAX_STARS:
        return number
    return None


def list_books(body, query):
    books = list(models.BOOKS)
    if "min_rating" in query:
        minimum = whole_stars(query["min_rating"])
        if minimum is None:
            message = "min_rating must be a number from 1 to %d" % config.MAX_STARS
            return 400, {"error": message}
        books = [b for b in books
                 if models.rating_of(b.id) is not None and models.rating_of(b.id) >= minimum]
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * config.PAGE_SIZE
    return 200, [book_json(b) for b in books[start:start + config.PAGE_SIZE]]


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
    member = models.find_member(member_id)
    if member.suspended:
        return 409, {"error": "the member is suspended"}
    if models.count_loans(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    loan = models.lend(book_id, member_id)
    return 201, loan_json(loan)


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
    if models.find_loan(book_id) is None:
        return 404, {"error": "the book is not out"}
    loan = models.give_back(book_id)
    answer = loan_json(loan)
    return 200, answer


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


# The route table: (method, path, handler).
ROUTES = [
    ("GET", "/books", list_books),
    ("POST", "/books", create_book),
    ("GET", "/isbn", find_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/suspend", create_suspend),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/returns", create_return),
    ("POST", "/books/rate", rate_book),
    ("GET", "/books/top", list_top_books),
    ("GET", "/log", list_log),
    ("POST", "/log/clear", clear_log),
]
