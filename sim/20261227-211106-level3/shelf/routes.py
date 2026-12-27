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
        "available": not models.is_out(book.id),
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


def page_size(query):
    """The per_page value, config.PAGE_SIZE when it is not in the query.

    Return None when it is not a number from 1 to config.MAX_PAGE_SIZE.
    """
    if "per_page" not in query:
        return config.PAGE_SIZE
    try:
        number = int(query["per_page"])
    except ValueError:
        return None
    if 1 <= number <= config.MAX_PAGE_SIZE:
        return number
    return None


def list_books(body, query):
    try:
        books = models.select_books(query.get("q"), query.get("sort"), query.get("available"))
    except ValueError as err:
        return 400, {"error": str(err)}
    reference = query.get("reference")
    if reference is not None:
        if reference not in ("yes", "no"):
            return 400, {"error": "reference must be yes or no"}
        books = [b for b in books if b.reference == (reference == "yes")]
    size = page_size(query)
    if size is None:
        return 400, {"error": "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE}
    page = max(int(query.get("page", "1")), 1)
    start = (page - 1) * size
    return 200, [book_json(b) for b in books[start:start + size]]


def list_authors(body, query):
    return 200, [{"author": name, "books": count} for name, count in models.authors()]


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
    member = models.set_suspended(member_id, bool(body.get("suspended", True)))
    if member is None:
        return 404, {"error": "no such member"}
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
    if models.find_member(member_id).suspended:
        return 409, {"error": "the member is suspended"}
    if models.loan_count(member_id) >= config.MAX_LOANS:
        return 409, {"error": "the member has too many loans"}
    if models.find_book(book_id).reference:
        return 409, {"error": "the book stays in the library"}
    loan = models.lend(book_id, member_id)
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
    try:
        models.set_reference(book, reference)
    except ValueError as err:
        return 409, {"error": str(err)}
    return 200, book_json(book)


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
    ("GET", "/authors", list_authors),
    ("POST", "/books/reference", set_book_reference),
    ("GET", "/isbn", find_isbn),
    ("GET", "/members", list_members),
    ("POST", "/members", create_member),
    ("POST", "/members/suspend", suspend_member),
    ("GET", "/loans", list_loans),
    ("POST", "/loans", create_loan),
    ("POST", "/returns", create_return),
]
